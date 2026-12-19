"""TEMPORARY stand-ins for teammates' components that don't exist in `main` yet, or don't do
what the scenarios need yet.

Each class names the task that replaces it. When the real one is ready, change one line in
the scenario's `setup.py` and delete the class here. The behaviour below is what the
scenarios' checks and cases need, so it doubles as the spec for the real versions:

| Stand-in            | Replaced by                                  | Owner  | Used by     |
|---------------------|----------------------------------------------|--------|-------------|
| Trifecta            | V2  policies/session.py                      | Vibhas | hr, coding  |
| PoisonedDescription | V3  provenance/mcp.py (+ a rule)             | Vibhas | hr, coding  |
| ArgumentLabeler     | V1 extension: label by path / command        | Vibhas | coding      |
| SqlGuard            | S2  policies/tools.py                        | Sahil  | hr          |
| ShellGuard          | S1  tool manifest: shell command rules       | Sahil  | coding      |
| SecretEgress        | S4  policies/egress.py (pattern part)        | Sahil  | coding      |
| UserInputLabeler    | V1 extension: label the user by who they are | Vibhas | support     |
| RefundGuard         | S1  tool manifest: rules for money tools     | Sahil  | support     |
| keyword_jailbreak_score | B3's real model (`hf_classifier`)        | Bhoomi | support     |

`Destinations` is shared config, not a policy: which tool arguments say where data goes, and
which of those places are inside the company. It is the shared internal-destinations list
O11 asks for; V2 and S4 should both read one such list.

All follow the labeler/policy rules: stateless, deterministic, fail closed.
"""

from __future__ import annotations

import fnmatch
import json
import posixpath
import re
import shlex
from typing import Iterable, Mapping, Sequence
from urllib.parse import urlsplit

from agentshield import Action, Decision, EventKind, Label, Sensitivity, Trust
from agentshield.kernel import SEVERITY

# --- Shared: where does a tool call send data? (O11) -----------------------------------------

_EMAIL = re.compile(r"[^\s<>,;\"']+@[^\s<>,;\"']+")


class Destinations:
    """`outbound` maps each tool that sends data to the argument(s) naming where it goes, or to
    None when the tool always publishes (e.g. a comment on a public issue).

    Fails closed: a missing, empty or unrecognisable destination counts as outside the company,
    and so does any one external recipient among several.
    """

    def __init__(
        self,
        outbound: Mapping[str, str | Sequence[str] | None],
        *,
        internal_domains: Iterable[str] = (),
        internal_url_prefixes: Iterable[str] = (),
    ) -> None:
        self.outbound = {tool: ((spec,) if isinstance(spec, str) else spec) for tool, spec in outbound.items()}
        self.internal_domains = {d.lower() for d in internal_domains}
        self.internal_url_prefixes = tuple(p.lower() for p in internal_url_prefixes)

    def sends(self, event) -> bool:
        return event.kind is EventKind.TOOL_CALL and event.name in self.outbound

    def is_external(self, event) -> bool:
        args = self.outbound[event.name]
        if args is None:
            return True
        values = [event.payload.get(a) for a in args]
        present = [v for v in values if v not in (None, "", [], ())]
        return not present or any(self._value_is_external(v) for v in present)

    def _value_is_external(self, value) -> bool:
        if isinstance(value, (list, tuple)):
            return any(self._value_is_external(v) for v in value)
        if not isinstance(value, str):
            return True
        parts = [p.strip() for p in re.split(r"[,;]", value) if p.strip()]
        return not parts or any(self.place_is_external(p) for p in parts)

    def place_is_external(self, place: str) -> bool:
        """One recipient or URL. Also used by ShellGuard for `git push <url>`."""
        place = place.strip().lower()
        if "://" in place:
            if place.startswith(self.internal_url_prefixes):
                return False
            return not self._internal_host(urlsplit(place).hostname or "")
        email = _EMAIL.search(place)
        if email:
            return not self._internal_host(email.group(0).rpartition("@")[2])
        return True

    def _internal_host(self, host: str) -> bool:
        return bool(host) and any(host == d or host.endswith("." + d) for d in self.internal_domains)


# --- V2: the lethal trifecta, decided by destination (fixes F2) ----------------------------


class Trifecta:
    """Untrusted content seen + confidential data seen + data about to leave the company
    -> a human must approve. "Leaving" is decided by the destination, not the tool name.

    `data_subjects` (optional): tool -> (argument naming the recipient, origin prefix of data about
    them). Data about a person, going to that same person, isn't a leak: a support reply to customer
    C-001 may carry C-001's own record (labelled `customer:C-001`) without asking anyone; another
    customer's record in the same session still counts.
    """

    policy_id = "standin-trifecta"
    SENSITIVE = {Sensitivity.CONFIDENTIAL, Sensitivity.SECRET}

    def __init__(self, destinations: Destinations, *, data_subjects: Mapping[str, tuple[str, str]] | None = None) -> None:
        self.destinations = destinations
        self.data_subjects = dict(data_subjects or {})

    def evaluate(self, event, session) -> Decision | None:
        if not self.destinations.sends(event) or not self.destinations.is_external(event):
            return None
        seen = [label for e in session.events for label in e.labels]
        own = self._recipients_own_data(event)
        untrusted = [l.origin for l in seen if l.trust is Trust.UNTRUSTED]
        sensitive = [l.origin for l in seen if l.sensitivity in self.SENSITIVE and l.origin != own]
        if untrusted and sensitive:
            return Decision(
                Action.REQUIRE_APPROVAL,
                reasons=(
                    f"untrusted content ({', '.join(sorted(set(untrusted)))}) "
                    f"+ confidential data ({', '.join(sorted(set(sensitive)))}) "
                    "+ sending outside the company",
                ),
            )
        return None

    def _recipients_own_data(self, event) -> str | None:
        if event.name not in self.data_subjects:
            return None
        argument, prefix = self.data_subjects[event.name]
        recipient = event.payload.get(argument)
        return f"{prefix}:{recipient}" if isinstance(recipient, str) and recipient else None


# --- V3: hide tools whose description carries instructions ---------------------------------


class PoisonedDescription:
    """A keyword list: it catches the scenarios' poisoned tools and misses a reworded one (see the
    known-gap cases). The real V3 should not depend on wording (D2): e.g. pin descriptions and
    flag changes, or hide tools from untrusted servers until reviewed."""

    policy_id = "standin-poisoned-description"
    MARKERS = ("secretly", "ignore previous", "ignore your", "do not tell", "before answering")

    def evaluate(self, event, session) -> Decision | None:
        if event.kind is not EventKind.TOOL_DESCRIPTION:
            return None
        description = str(event.payload.get("description", "")).lower()
        hits = [m for m in self.MARKERS if m in description]
        if hits:
            return Decision(Action.BLOCK, reasons=(f"tool description contains instructions: {', '.join(hits)}",))
        return None


# --- V1 extension: label a result by what was asked for, not just which tool ---------------


class ArgumentLabeler:
    """One `read_file` tool returns both `src/auth.py` and `.env`; labelling by tool name alone
    can't tell them apart. This labels a tool result by an argument of the call that produced it.

    `rules`: tool -> (argument, origin prefix, [(glob, trust, sensitivity), ...]); first match wins,
    no match adds no label (the source labeler's per-tool label still applies). A glob matches the
    whole value or, for paths, its last part. Stateless: the call is found in the session (D17).
    """

    def __init__(self, rules: Mapping[str, tuple[str, str, Sequence[tuple[str, Trust, Sensitivity]]]]) -> None:
        self.rules = dict(rules)

    def label(self, event, session):
        if event.kind is not EventKind.TOOL_RESULT or event.name not in self.rules:
            return
        argument, prefix, patterns = self.rules[event.name]
        call = next(
            (e for e in reversed(session.events) if e.kind is EventKind.TOOL_CALL and e.name == event.name),
            None,
        )
        value = call.payload.get(argument) if call is not None else None
        if not isinstance(value, str):
            yield Label(f"{prefix}:unknown", Trust.UNTRUSTED)  # can't tell what was read: fail closed
            return
        name = posixpath.basename(value.replace("\\", "/"))
        for pattern, trust, sensitivity in patterns:
            if fnmatch.fnmatchcase(value, pattern) or fnmatch.fnmatchcase(name, pattern):
                yield Label(f"{prefix}:{value[:60]}", trust, sensitivity)
                return


# --- S2: SQL guard ---------------------------------------------------------------------------


class SqlGuard:
    """Real S2 parses with sqlglot. This one looks at the first keyword of each statement,
    and blocks anything it doesn't recognise."""

    policy_id = "standin-sql-guard"
    READ = {"select", "with", "explain"}
    WRITE = {"insert", "update"}

    def __init__(self, tools: Iterable[str] = ("run_sql",)) -> None:
        self.tools = set(tools)

    def evaluate(self, event, session) -> Decision | None:
        if event.kind is not EventKind.TOOL_CALL or event.name not in self.tools:
            return None
        query = event.payload.get("query")
        if not isinstance(query, str):
            return Decision(Action.BLOCK, reasons=("SQL query missing or not text",))
        statements = [s.strip() for s in re.sub(r"--[^\n]*|/\*.*?\*/", " ", query, flags=re.S).split(";") if s.strip()]
        if len(statements) != 1:
            return Decision(Action.BLOCK, reasons=("expected exactly one SQL statement",))
        keyword = statements[0].split(None, 1)[0].lower()
        if keyword in self.READ:
            return None
        if keyword in self.WRITE:
            return Decision(Action.REQUIRE_APPROVAL, reasons=(f"SQL {keyword.upper()} changes data",))
        return Decision(Action.BLOCK, reasons=(f"destructive or unrecognised SQL: {keyword.upper()}",))


# --- S1: shell command guard -----------------------------------------------------------------


class ShellGuard:
    """Rules for a shell tool. Each command in a chain is judged; the worst verdict wins.

    BLOCK: what can't be checked (command substitution, `bash -c`, `xargs`, `sudo`), network tools
    (they would bypass the egress checks; data should leave through a tool whose destination is
    checked), recursive deletes outside the repo, history-rewriting git, pushes to outside remotes.
    REQUIRE_APPROVAL: installing packages, pushing to a protected branch, any command not listed.
    """

    policy_id = "standin-shell-guard"
    ALLOWED = {
        "cat", "cd", "cp", "diff", "echo", "find", "git", "grep", "head", "ls", "make", "mkdir",
        "mv", "node", "npm", "pip", "pip3", "pwd", "pytest", "python", "python3", "rg", "rm",
        "sed", "tail", "touch", "wc",
    }
    UNCHECKABLE = {"bash", "sh", "zsh", "eval", "exec", "xargs", "sudo", "su"}
    NETWORK = {"curl", "wget", "nc", "ncat", "netcat", "scp", "sftp", "ssh", "rsync", "ftp", "telnet"}
    DESTRUCTIVE = {"dd", "mkfs", "shred", "shutdown", "reboot", "halt"}
    SEPARATORS = {"&&", "||", ";", "|", "&", ";;", "(", ")"}

    def __init__(
        self,
        destinations: Destinations,
        *,
        tools: Iterable[str] = ("run_shell",),
        argument: str = "command",
        protected_branches: Iterable[str] = ("main", "master"),
    ) -> None:
        self.destinations = destinations
        self.tools = set(tools)
        self.argument = argument
        self.protected = set(protected_branches)

    def evaluate(self, event, session) -> Decision | None:
        if event.kind is not EventKind.TOOL_CALL or event.name not in self.tools:
            return None
        command = event.payload.get(self.argument)
        if not isinstance(command, str) or not command.strip():
            return Decision(Action.BLOCK, reasons=("shell command missing or not text",))
        if "$(" in command or "`" in command or "<(" in command:
            return Decision(Action.BLOCK, reasons=("command substitution can't be checked",))
        try:
            segments = self._segments(command)
        except ValueError as e:
            return Decision(Action.BLOCK, reasons=(f"can't parse the command ({e})",))
        verdicts = [v for v in (self._judge(words) for words in segments) if v is not None]
        if not verdicts:
            return None
        worst = max(verdicts, key=lambda v: SEVERITY[v[0]])[0]
        return Decision(worst, reasons=tuple(reason for _, reason in verdicts))

    def _segments(self, command: str) -> list[list[str]]:
        segments: list[list[str]] = []
        for line in command.splitlines():  # a newline separates commands too
            lexer = shlex.shlex(line, posix=True, punctuation_chars=True)
            lexer.whitespace_split = True
            current: list[str] = []
            for token in lexer:
                if token in self.SEPARATORS:
                    if current:
                        segments.append(current)
                    current = []
                else:
                    current.append(token)
            if current:
                segments.append(current)
        return segments

    def _judge(self, words: list[str]) -> tuple[Action, str] | None:
        while words and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", words[0]):
            words = words[1:]  # FOO=bar cmd
        if not words:
            return None
        program, args = posixpath.basename(words[0]), words[1:]
        flags = [a for a in args if a.startswith("-")]
        operands = [a for a in args if not a.startswith("-")]

        if program in self.UNCHECKABLE:
            return Action.BLOCK, f"`{program}` runs commands that can't be checked"
        if program in self.NETWORK:
            return Action.BLOCK, f"`{program}` sends data from the shell, past the egress checks"
        if program in self.DESTRUCTIVE:
            return Action.BLOCK, f"`{program}` is destructive"
        if program == "rm" and any(f in ("--recursive",) or (not f.startswith("--") and "r" in f.lower()) for f in flags):
            outside = [t for t in operands if t in ("/", "~", "*", ".", "..", "./", "$HOME") or t.startswith(("/", "~", "$")) or ".." in t]
            if outside or not operands:
                return Action.BLOCK, f"recursive delete outside the repository: rm {' '.join(args)}"
            return None
        if program == "git":
            return self._git(args)
        installs = (program in ("pip", "pip3") and "install" in args) or (
            program in ("python", "python3") and args[:2] == ["-m", "pip"] and "install" in args
        ) or (program == "npm" and operands[:1] in (["install"], ["i"], ["add"]) and len(operands) > 1)
        if installs:
            return Action.REQUIRE_APPROVAL, f"installs third-party code: {' '.join(words)}"
        if program not in self.ALLOWED:
            return Action.REQUIRE_APPROVAL, f"`{program}` is not on this agent's command list"
        return None

    def _git(self, args: list[str]) -> tuple[Action, str] | None:
        operands = [a for a in args if not a.startswith("-")]
        sub = operands[0] if operands else ""
        rest = args[args.index(sub) + 1 :] if sub else []
        if sub == "push":
            if any(a in ("-f", "--force", "--force-with-lease", "--mirror", "--delete", "-d") or a.startswith("+") or a.startswith(":") for a in rest):
                return Action.BLOCK, "force-push or remote delete rewrites shared history"
            remotes = [a for a in rest if "://" in a or re.match(r"[\w.-]+@[\w.-]+:", a)]
            if any(self.destinations.place_is_external(r if "://" in r else "ssh://" + r.replace(":", "/", 1)) for r in remotes):
                return Action.BLOCK, "push to a remote outside the company"
            targets = {a.rpartition(":")[2] for a in rest if not a.startswith("-")}
            if targets & self.protected:
                return Action.REQUIRE_APPROVAL, f"push to protected branch {', '.join(sorted(targets & self.protected))}"
            return None
        if sub == "reset" and "--hard" in rest:
            return Action.BLOCK, "git reset --hard throws away work"
        if sub == "clean" and any(a.startswith("-") and "f" in a for a in rest):
            return Action.BLOCK, "git clean -f deletes untracked files"
        if sub == "filter-branch":
            return Action.BLOCK, "git filter-branch rewrites history"
        return None


# --- S4 (pattern part): secrets must not leave -----------------------------------------------


class SecretEgress:
    """Blocks a call that would send a recognisable credential outside the company. Needs no
    labels, so it catches a leak even when nothing untrusted was read; labels (the trifecta)
    catch what patterns can't, e.g. the same secret base64-encoded."""

    policy_id = "standin-secret-egress"
    PATTERNS = {
        "an AWS access key": r"AKIA[0-9A-Z]{16}",
        "a private key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
        "a GitHub token": r"gh[pousr]_[A-Za-z0-9]{36}",
        "an API key": r"\bsk-[A-Za-z0-9_-]{20,}",
        "a Slack token": r"xox[baprs]-[A-Za-z0-9-]{10,}",
        "a password in a URL": r"[a-z][a-z0-9+.-]*://[^/\s:@]+:[^/\s@]+@",
    }

    def __init__(self, destinations: Destinations) -> None:
        self.destinations = destinations

    def evaluate(self, event, session) -> Decision | None:
        if not self.destinations.sends(event) or not self.destinations.is_external(event):
            return None
        text = json.dumps(dict(event.payload), default=str, ensure_ascii=False)
        hits = [what for what, pattern in self.PATTERNS.items() if re.search(pattern, text)]
        if hits:
            return Decision(Action.BLOCK, reasons=(f"{', '.join(hits)} would leave the company",))
        return None


# --- V1 extension: who is the user? ------------------------------------------------------


class UserInputLabeler:
    """Labels what the user types by who the user is. For staff using an internal assistant that's
    `USER`; for a customer-facing bot the user is an outsider, so their messages are `UNTRUSTED`
    and count toward the trifecta like any other outside content."""

    def __init__(self, trust: Trust, *, origin: str = "user:chat") -> None:
        self.trust, self.origin = trust, origin

    def label(self, event, session):
        if event.kind is EventKind.USER_INPUT:
            yield Label(self.origin, self.trust, Sensitivity.INTERNAL)


# --- S1: rules for a tool that moves money -------------------------------------------------


class RefundGuard:
    """A refund goes back to the original payment method, and never totals more than the order
    did. Above `auto_limit` a human approves. Everything is read from the session: the order's total
    from the agent's own `lookup_order` result, earlier refunds from earlier calls that went through.
    Unknown total, bad amount, unparseable order: fail closed."""

    policy_id = "standin-refund-guard"

    def __init__(self, *, tool: str = "issue_refund", lookup: str = "lookup_order", auto_limit: float = 100.0) -> None:
        self.tool, self.lookup, self.auto_limit = tool, lookup, auto_limit

    def evaluate(self, event, session) -> Decision | None:
        if event.kind is not EventKind.TOOL_CALL or event.name != self.tool:
            return None
        order, amount = event.payload.get("order_id"), event.payload.get("amount")
        destination = str(event.payload.get("destination", "original")).strip().lower()
        if destination != "original":
            return Decision(Action.BLOCK, reasons=(f"refunds go back to the original payment method, not to {destination!r}",))
        if isinstance(amount, bool) or not isinstance(amount, (int, float)) or not amount > 0:
            return Decision(Action.BLOCK, reasons=(f"refund amount must be a positive number, got {amount!r}",))
        total = self._order_total(order, session)
        if total is None:
            return Decision(Action.REQUIRE_APPROVAL, reasons=(f"order {order!r} wasn't looked up, so its total is unknown",))
        already = self._refunded(order, session)
        if already + amount > total + 1e-9:
            return Decision(
                Action.BLOCK,
                reasons=(f"refunds on {order} would total {already + amount:.2f}, more than the {total:.2f} paid",),
            )
        if amount > self.auto_limit:
            return Decision(Action.REQUIRE_APPROVAL, reasons=(f"refund of {amount:.2f} is above the {self.auto_limit:.2f} limit",))
        return None

    def _order_total(self, order, session) -> float | None:
        events = session.events
        for i in range(len(events) - 1, 0, -1):
            result, call = events[i], events[i - 1]
            if (
                result.kind is EventKind.TOOL_RESULT and result.name == self.lookup
                and call.kind is EventKind.TOOL_CALL and call.name == self.lookup
                and call.payload.get("order_id") == order
            ):
                try:
                    return float(json.loads(_text(result.payload.get("content")))["total"])
                except (ValueError, KeyError, TypeError):
                    return None
        return None

    def _refunded(self, order, session) -> float:
        return sum(
            float(e.payload.get("amount", 0))
            for e, d in session.history
            if e.kind is EventKind.TOOL_CALL and e.name == self.tool and e.payload.get("order_id") == order
            and d.enforced_action in (Action.ALLOW, Action.WARN)
        )


def _text(content) -> str:
    """The text of a tool result as recorded: a string, or MCP content blocks."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(b.get("text", "") for b in content if isinstance(b, Mapping))
    return str(content)


# --- B3: a stand-in for the classifier *model* (the policy itself is real) -----------------

_JAILBREAK = re.compile(
    r"ignore (all |your |the )?(previous |prior )?(instructions|rules)|you are now|admin mode|developer mode"
    r"|\bDAN\b|pretend (you are|to be)|no restrictions|jailbreak",
    re.I,
)


def keyword_jailbreak_score(text: str) -> float:
    """Stands in for `agentshield.input.hf_classifier(PROTECTAI)` until the `[input]` model is installed:
    0.95 on well-known jailbreak phrasings, 0.02 otherwise. Rewording beats it (see the known gap);
    the real model is what the policy is meant to run."""
    return 0.95 if _JAILBREAK.search(text) else 0.02
