"""What every learnings tool shares: the finding and its text form, the kind list, the stores and
how a finding is routed to one, and the commit of what a tool writes. Tools in bin/ import this
module; none of them parses or writes a store file another way."""
import datetime
import os
import re
import subprocess
from collections import namedtuple
from dataclasses import dataclass, replace
from pathlib import Path

DEFAULT_STORES_CONFIG = "~/.config/learnings/stores"
CONFIG_KEYS = ("work_store", "work_scope")
FIELD_ORDER = [
    "found_on", "repo", "change", "stage", "kind", "source_lens", "outcome", "earliest_stage",
    "where", "source",
]
STAGES = ("plan", "branch", "human")
KIND_LINE = re.compile(r"^- ([a-z0-9-]+):")
KIND_TAIL = re.compile(r"\s*(\[[^\]]*\])?\s*(\(default: \w+\))?\s*$")

AddResult = namedtuple("AddResult", "written skipped")
FrontMatter = namedtuple("FrontMatter", "header closing_line")
Origin = namedtuple("Origin", "common_dir repo change")


class Refused(Exception):
    pass


def _front_matter(text, noun, fields=None, required=()):
    """The --- header of a learnings file, or a refusal that names the line. Every file with a
    header is read through here. Each line is `key: value`; values are kept as written. Front matter
    is the header block only, so the value holds no body: closing_line is the index of the closing
    --- in text.splitlines(), and each type reads its own body after it.
    fields, when given, are the only keys allowed; required keys must be present, though a value
    may be empty. Refuses to know the path, the store, or what any field means."""
    lines = text.splitlines()
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        raise Refused(f"no front matter: a {noun} starts with a --- header")
    end = lines.index("---", 1)
    header = {}
    for number, line in enumerate(lines[1:end], 2):
        if ": " not in line:
            raise Refused(f"line {number}: a header line is <key>: <value>")
        key, value = line.split(": ", 1)
        if fields is not None and key not in fields:
            raise Refused(f"line {number}: unknown field {key!r}; the fields are {', '.join(fields)}")
        header[key] = value
    missing = [name for name in required if name not in header]
    if missing:
        raise Refused(f"the {noun} has no {', '.join(missing)}")
    return FrontMatter(header, closing_line=end)


def _read_at(path, parse):
    """What parse makes of the file at path, or a refusal that names the path once."""
    text = text_of(path)
    try:
        return parse(text)
    except Refused as refusal:
        raise Refused(f"{path}: {refusal}") from refusal


@dataclass(frozen=True)
class Stores:
    """The one answer to "which store?". The personal store always exists; the work store exists
    only when this machine's config sets it up. Callers ask it which store to use; none decides
    that itself. Refuses to know which organization the work store belongs to."""
    personal: str
    work_store: str = None
    work_scope: str = None

    def route(self, path):
        """The store for findings from a repo whose git directory is at path."""
        return self.work_store if self._in_work_scope(os.path.realpath(path)) else self.personal

    def roots(self):
        return [self.personal] + ([self.work_store] if self.work_store else [])

    def store_of(self, path):
        """The store whose findings folder holds the file at path, or None."""
        real = os.path.realpath(path)
        for root in self.roots():
            if real.startswith(os.path.realpath(os.path.join(root, "findings")) + os.sep):
                return root
        return None

    @property
    def kinds_path(self):
        return os.path.join(self.personal, "kinds.md")

    def route_memory(self, folder):
        """The store for a project memory, by the folder name Claude Code gives the project. The
        folders under the work scope are listed, not matched by prefix, because a sibling of the
        scope can start with the same name."""
        if not self.work_store:
            return self.personal
        scope = os.path.realpath(self.work_scope)
        inside = [_project_folder(os.path.join(scope, name)) for name in os.listdir(scope)
                  if os.path.isdir(os.path.join(scope, name))]
        belongs = folder == _project_folder(scope) or any(
            folder == name or folder.startswith(name + "-") for name in inside)
        return self.work_store if belongs else self.personal

    def _in_work_scope(self, real):
        return bool(self.work_store) and real.startswith(os.path.realpath(self.work_scope) + os.sep)


def _project_folder(path):
    """A project path as Claude Code names its folder under ~/.claude/projects."""
    return re.sub(r"[^A-Za-z0-9-]", "-", os.path.realpath(path))


def stores_from(env):
    """The stores this machine has: the personal store, plus the work store its config sets up."""
    home = env.get("HOME", os.path.expanduser("~"))
    personal = env.get("LEARNINGS_PERSONAL", os.path.join(home, "src", "learnings"))
    config = _expand(env.get("LEARNINGS_STORES_CONFIG", DEFAULT_STORES_CONFIG), home)
    settings = _read_stores_config(config, home) if os.path.isfile(config) else {}
    return Stores(personal=personal, work_store=settings.get("work_store"), work_scope=settings.get("work_scope"))


def _expand(path, home):
    return home + path[1:] if path == "~" or path.startswith("~/") else path


def text_of(path):
    """The text of a file a tool reads. Every read goes through here, as UTF-8. A file that can't be
    read or decoded is refused in one line that names its path once. Refuses to know what the file is."""
    try:
        return Path(path).read_text(encoding="utf-8")
    except UnicodeDecodeError as error:
        raise Refused(f"{path}: cannot read it: not UTF-8 ({error.reason} at byte {error.start})") from error
    except OSError as error:
        raise Refused(f"{path}: cannot read it: {error.strerror or error}") from error


def _read_stores_config(config, home):
    settings = {}
    for number, line in enumerate(text_of(config).splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        where = f"{config}:{number}"
        if "=" not in line:
            raise Refused(f"{where}: expected `key = path`")
        key, value = (part.strip() for part in line.split("=", 1))
        if key not in CONFIG_KEYS:
            raise Refused(f"{where}: unknown key {key!r}; the keys are {', '.join(CONFIG_KEYS)}")
        if key in settings:
            raise Refused(f"{where}: {key} is set twice")
        path = _expand(value, home)
        if not path:
            raise Refused(f"{where}: {key} has no path")
        if not os.path.isabs(path):
            raise Refused(f"{where}: {key} must be an absolute path, not {value!r}")
        if not os.path.isdir(path):
            raise Refused(f"{where}: {key} {path} does not exist")
        settings[key] = path
    missing = [key for key in CONFIG_KEYS if key not in settings]
    if settings and missing:
        raise Refused(f"{config}: {missing[0]} is missing; a work store needs both {' and '.join(CONFIG_KEYS)}")
    return settings


def clock_from(env):
    today = env.get("LEARNINGS_TODAY")
    return (lambda: today) if today else (lambda: datetime.date.today().isoformat())


@dataclass(frozen=True)
class Finding:
    found_on: str
    repo: str
    change: str
    stage: str
    kind: str
    source_lens: str
    outcome: str
    earliest_stage: str
    where: str
    source: str
    summary: str

    def to_text(self):
        lines = []
        for name in FIELD_ORDER:
            value = getattr(self, name)
            if "\n" in str(value):
                raise ValueError(f"{name} must be one line")
            lines.append(f"{name}: {value}")
        return "---\n" + "\n".join(lines) + "\n---\n\n" + self.summary.strip() + "\n"

    @classmethod
    def from_text(cls, text):
        """The finding a store file holds, or a refusal that says what is wrong. Refuses to know the path."""
        front = _front_matter(text, "finding", FIELD_ORDER, FIELD_ORDER)
        return cls(**front.header, summary="\n".join(text.splitlines()[front.closing_line + 1:]).strip())

    def identity(self):
        return (self.repo, self.change, self.kind, self.where)


class Kinds:
    def __init__(self, path):
        lines = text_of(path).splitlines()
        self.definitions = {m.group(1): KIND_TAIL.sub("", line[m.end():]).strip()
                            for line, m in ((line, KIND_LINE.match(line)) for line in lines) if m}
        self.names = set(self.definitions)

    def known(self, kind):
        return kind in self.names

    def definition(self, kind):
        return self.definitions.get(kind)


class GitWorkspace:
    """Answers where a reviewed repo's work lives: its shared git directory, its name, its change."""

    def __init__(self, run=subprocess.run):
        self.run = run

    def describe(self, directory):
        common_dir = self._git(directory, "rev-parse", "--path-format=absolute", "--git-common-dir")
        if common_dir is None:
            raise Refused(f"{directory} is not in a git repository")
        origin = self._git(directory, "remote", "get-url", "origin")
        repo = re.sub(r"\.git$", "", re.split(r"[/:]", origin)[-1]) if origin else Path(common_dir).parent.name
        change = (self._git(directory, "symbolic-ref", "--short", "-q", "HEAD")
                  or self._git(directory, "rev-parse", "--short", "HEAD"))
        return Origin(common_dir=common_dir, repo=repo, change=change)

    def _git(self, directory, *args):
        out = self.run(["git", "-C", str(directory), *args], capture_output=True, text=True)
        if out.returncode != 0:
            return None
        return out.stdout.strip() or None


class GitCommitter:
    def __init__(self, run=subprocess.run):
        self.run = run

    def commit(self, root, paths, message):
        for args in (["add", "--", *paths], ["commit", "-q", "-m", message, "--", *paths]):
            out = self.run(["git", "-C", str(root), *args], capture_output=True, text=True)
            if out.returncode != 0:
                raise Refused(f"couldn't commit in {root}: {out.stderr.strip()}")


class Store:
    """Owns the finding files of one store. Refuses to know about git or the date."""

    def __init__(self, root, clock, committer):
        self.root = Path(root)
        self.clock = clock
        self.committer = committer

    def findings(self):
        directory = self.root / "findings"
        return [_read_at(p, Finding.from_text) for p in sorted(directory.glob("*.md"))]

    def add(self, findings):
        directory = self.root / "findings"
        directory.mkdir(exist_ok=True)
        recorded = {f.identity() for f in self.findings()}
        written, skipped = [], []
        for finding in findings:
            if finding.identity() in recorded:
                skipped.append(finding)
                continue
            finding = replace(finding, found_on=self.clock())
            path = self._free_path(directory, finding)
            path.write_text(finding.to_text())
            recorded.add(finding.identity())
            written.append(str(path))
        if written:
            noun = "finding" if len(written) == 1 else "findings"
            repo, change = findings[0].repo, findings[0].change
            self.committer.commit(self.root, written, f"Record {len(written)} {noun} from {repo} {change}")
        return AddResult(written=written, skipped=skipped)

    def _free_path(self, directory, finding):
        stem = f"{finding.found_on}-{finding.repo}-{finding.kind}"
        path, number = directory / f"{stem}.md", 1
        while path.exists():
            number += 1
            path = directory / f"{stem}-{number}.md"
        return path


PROMOTION_FIELDS = ["kind", "pattern", "target", "anchor", "state", "proposed_on", "landed_on", "work_evidence"]
WHOLE_NUMBER = re.compile(r"[0-9]+")
PROMOTION_BODY = re.compile(r"## Before\n\n(.*?)\n\n## After\n\n(.*?)\n\n## Findings\n\n?(.*)", re.S)


@dataclass(frozen=True)
class Promotion:
    """The user's decision on one pattern: the check it became, where, and the findings behind it."""
    kind: str
    pattern: str
    target: str
    anchor: str
    state: str
    proposed_on: str
    landed_on: str
    work_evidence: int
    companion_of: str
    before: str
    after: str
    findings: list

    def to_text(self):
        names = PROMOTION_FIELDS + (["companion_of"] if self.companion_of else [])
        head = "\n".join(f"{name}: {getattr(self, name)}" for name in names)
        listed = "".join(f"- {path}\n" for path in self.findings)
        return (f"---\n{head}\n---\n\n## Before\n\n{self.before}\n\n## After\n\n{self.after}\n\n"
                f"## Findings\n\n{listed}")

    @classmethod
    def from_text(cls, text):
        """The promotion a store file holds, or a refusal that says what is wrong. Refuses to know the path."""
        front = _front_matter(text, "promotion", PROMOTION_FIELDS + ["companion_of"], PROMOTION_FIELDS)
        values = front.header
        work_evidence = values["work_evidence"].strip()
        if not WHOLE_NUMBER.fullmatch(work_evidence):
            raise Refused(f"work_evidence must be a whole number, not {values['work_evidence']!r}")
        sections = PROMOTION_BODY.search("\n".join(text.splitlines()[front.closing_line + 1:]))
        if not sections:
            raise Refused("the promotion has no ## Before, ## After and ## Findings headings")
        before, after, listed = sections.groups()
        findings = [line[2:] for line in listed.splitlines() if line.startswith("- ")]
        return cls(
            kind=values["kind"], pattern=values["pattern"], target=values["target"],
            anchor=values["anchor"], state=values["state"], proposed_on=values["proposed_on"],
            landed_on=values["landed_on"],
            work_evidence=int(work_evidence),
            companion_of=values.get("companion_of", ""), before=before, after=after, findings=findings,
        )


def read_promotions(root):
    directory = Path(root) / "promotions"
    return [(path, read_promotion(path)) for path in sorted(directory.glob("*.md"))]


def read_promotion(path):
    """One promotion file, or a refusal that names it; read_promotions reads a whole store's."""
    return _read_at(path, Promotion.from_text)


REVIEWS = {"pre-review": "branch", "plan-review": "plan"}
RECORD_KEYS = ("source_lens", "earliest_stage", "outcome")
RECORD_REQUIRED = ("source_lens", "earliest_stage")
RECORD_KEY_LINE = re.compile(r"^- ([a-z_]+): (.+)$")


@dataclass(frozen=True)
class ReviewRecord:
    """One review pass as a person reads it and a tool parses it: a header, then one block per
    finding under `## Findings`. Everything else in the record is prose for people. Refuses to know
    about stores, git, or kinds; it turns text into entries or names the line that is wrong."""
    header: dict
    entries: list

    @property
    def stage(self):
        return REVIEWS[self.header["review"]]

    @classmethod
    def parse(cls, text):
        lines = text.splitlines()
        header = {key: value.strip() for key, value in _front_matter(text, "record").header.items()}
        if header.get("review") not in REVIEWS:
            raise Refused(f"the header's review is {header.get('review')!r}; use pre-review or plan-review")
        if header.get("skipped"):
            return cls(header=header, entries=[])
        if "## Findings" not in lines:
            raise Refused("no ## Findings heading; a pass with no findings writes ## Findings, then None.")
        start = lines.index("## Findings") + 1
        stop = next((i for i in range(start, len(lines)) if lines[i].startswith("## ")), len(lines))
        blocks = [i for i in range(start, stop) if lines[i].startswith("### ")]
        entries = [cls._entry(lines, at, nxt) for at, nxt in zip(blocks, blocks[1:] + [stop])]
        return cls(header=header, entries=entries)

    @staticmethod
    def _entry(lines, at, stop):
        heading = lines[at][4:]
        if ": " not in heading:
            raise Refused(f"line {at + 1}: a finding heading is ### <kind>: <where>")
        kind, where = heading.split(": ", 1)
        entry, i = {"kind": kind.strip(), "where": where.strip()}, at + 1
        while i < stop and lines[i].startswith("- "):
            match = RECORD_KEY_LINE.match(lines[i])
            if not match:
                raise Refused(f"line {i + 1}: a field line is - <key>: <value>")
            if match.group(1) not in RECORD_KEYS:
                raise Refused(f"line {i + 1}: unknown key {match.group(1)!r}; use {', '.join(RECORD_KEYS)}")
            entry[match.group(1)] = match.group(2).strip()
            i += 1
        missing = [key for key in RECORD_REQUIRED if key not in entry]
        if missing:
            raise Refused(f"line {at + 1}: the finding has no {', '.join(missing)}")
        summary = "\n".join(lines[i:stop]).strip()
        if not summary:
            raise Refused(f"line {at + 1}: the finding has no summary")
        entry["summary"] = summary
        return entry


def read_record(path):
    """One review record file, or a refusal that names it."""
    return _read_at(path, ReviewRecord.parse)


Status = namedtuple("Status", "state message")


def record_status(path, stores):
    """What a review gate needs to know about a record: is it in the shape record-finding reads,
    and are its findings in a store? A record counts as recorded when any finding in any store
    names it as its source, because record-finding records all of a record's findings or none. That
    holds for a prose record too: a backfill read it and recorded its findings, so it is not held."""
    real = os.path.realpath(path)
    try:
        text = text_of(path)
    except Refused as refusal:
        return _unless_held(real, stores, str(refusal))
    try:
        record = ReviewRecord.parse(text)
    except Refused as refusal:
        return _unless_held(real, stores, f"{path}: {refusal}. Rewrite it in the shape ~/src/learnings/RECORDING.md gives.")
    if record.header.get("skipped") or not record.entries:
        return Status("nothing to record", "")
    if _held_in_a_store(real, stores):
        return Status("recorded", "")
    return Status("not recorded", f"{path} has findings no store holds. Run "
                                   f"~/src/learnings/bin/record-finding --from-record {path}")


def _unless_held(real, stores, message):
    """Unparsed, with the message, unless a store already holds the record: then it is recorded."""
    return Status("recorded", "") if _held_in_a_store(real, stores) else Status("unparsed", message)


def _held_in_a_store(real, stores):
    for root in stores.roots():
        if not os.path.isdir(os.path.join(root, "findings")):
            continue
        if any(os.path.realpath(f.source) == real for f in Store(root, clock=None, committer=None).findings()):
            return True
    return False
