"""Grounding: turn a description into one element of an observed window.

The Computer Use engine could already find an element, but only by an exact
name, a control type or an automation id. That is a lookup, not an
understanding: "the Save button", "the field next to Cancel" and the Tamil
equivalent all describe elements that have no such name.

Grounding reads the accessibility tree the adapter already produced and scores
every element against the description. It never guesses. When the best element
is not clearly better than the runner-up it refuses and reports the candidates,
so the caller or the owner chooses. A grounding that guesses is worse than a
grounding that refuses, because a wrong element becomes a wrong click.

Grounding is an observation. It reads the tree and it never sends input.

The vocabulary is small on purpose. It covers the controls this build has met
and the four languages this build speaks; anything outside it is reported as
not found rather than stretched into a match.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass, field
from typing import Any

#: Below this score nothing is grounded: the description did not describe an
#: element, it merely sounded like one.
GROUNDING_FLOOR = 0.5

#: A description that names no element at all, only its kind - "the second
#: button" - is grounded at this lower score, because the kind is the whole
#: description there.
GROUNDING_ROLE_FLOOR = 0.4

#: The winner must lead the runner-up by this much. Two elements that score the
#: same are a question for the owner, not a guess for the engine.
GROUNDING_MARGIN = 0.15

#: The score of a perfect match: the name matches exactly and the kind matches
#: too. The confidence is the score against this.
MAX_SCORE = 1.45

#: How many candidates a refusal reports.
MAX_CANDIDATES = 5

#: The statuses a grounding can have.
STATUS_GROUNDED = 'grounded'
STATUS_AMBIGUOUS = 'ambiguous'
STATUS_NOT_FOUND = 'not_found'

#: How much each piece of evidence is worth.
WEIGHT_EXACT = 1.0
WEIGHT_CONTAINS = 0.8
WEIGHT_SYNONYM = 0.75
WEIGHT_ROLE = 0.45
WEIGHT_CONTAINER = 0.35
WEIGHT_RELATION = 0.55
WEIGHT_NEIGHBOUR = 0.35
WEIGHT_OVERLAP = 0.5
PENALTY_WRONG_KIND = 0.2
PENALTY_WRONG_KIND_NAMED = 0.1
PENALTY_WRONG_PLACE = 0.2
PENALTY_DISABLED = 0.6

#: How close two elements have to be to count as neighbours, in pixels.
NEIGHBOUR_GAP_PX = 64


def _words(text: str) -> list[str]:
    """The word tokens of a string, in every script this build speaks.

    A combining vowel sign is part of its word: a Tamil word that lost its
    vowel sign would not match anything.
    """
    tokens: list[str] = []
    current: list[str] = []
    for char in text:
        if char.isalnum() or unicodedata.category(char).startswith('M'):
            current.append(char)
        else:
            if current:
                tokens.append(''.join(current))
                current = []
    if current:
        tokens.append(''.join(current))
    return tokens


def _normalise(text: str) -> str:
    """A phrase reduced to its words, so two spellings meet."""
    return ' '.join(_words(text)).casefold()


def _strip_articles(text: str) -> str:
    """Drop the articles from the front of a phrase."""
    tokens = text.split()
    while tokens and tokens[0] in ARTICLES:
        tokens.pop(0)
    return ' '.join(tokens)


def _contains(haystack: list[str], needle: list[str]) -> bool:
    """True when the needle sits inside the haystack, in order."""
    if not needle or len(needle) > len(haystack):
        return False
    return any(
        haystack[start:start + len(needle)] == needle
        for start in range(len(haystack) - len(needle) + 1)
    )


#: Words that name a kind of element, and the control types that carry them.
#: The longest phrase wins, so "menu item" is never read as "menu".
ROLE_TYPES: dict[str, tuple[str, ...]] = {
    'button': ('Button', 'SplitButton'),
    'field': ('Edit', 'Text', 'Document', 'ComboBox'),
    'textbox': ('Edit', 'Text', 'Document'),
    'input': ('Edit', 'Text', 'Document'),
    'checkbox': ('CheckBox',),
    'radio': ('RadioButton',),
    'menu item': ('MenuItem',),
    'menuitem': ('MenuItem',),
    'menu': ('Menu', 'MenuBar', 'MenuItem'),
    'tab': ('Tab', 'TabItem'),
    'list': ('List', 'ListItem', 'DataGrid', 'Tree', 'TreeItem'),
    'tree': ('Tree', 'TreeItem'),
    'toolbar': ('ToolBar', 'Toolbar'),
    'status bar': ('StatusBar',),
    'title bar': ('TitleBar',),
    'window': ('Window',),
    'cell': ('Cell', 'DataItem', 'Text'),
}

#: The words that say which kind of element is meant, in four languages.
ROLE_WORDS: dict[str, tuple[str, ...]] = {
    'button': ('button', 'btn', 'பொத்தான்', 'பொத்தானி'),
    'field': ('field', 'text box', 'textbox', 'input', 'புலம்'),
    'textbox': ('text box', 'textbox'),
    'input': ('input',),
    'checkbox': ('checkbox', 'check box', 'தேர்வு'),
    'radio': ('radio button', 'radio'),
    'menu item': ('menu item', 'துணைப் பட்டி'),
    'menu': ('menu', 'பட்டி'),
    'tab': ('tab', 'மேல்தட்டு'),
    'list': ('list', 'பட்டியல்'),
    'tree': ('tree', 'மரம்'),
    'toolbar': ('toolbar', 'tool bar', 'கருவி பட்டி'),
    'status bar': ('status bar',),
    'title bar': ('title bar',),
    'window': ('window', 'சாளி'),
}

#: What an element is called, and the control types that usually carry it.
#: The name fragments are matched against the element's own name, so a button
#: that says "Save" answers to "save".
TERMS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    'save': (('save',), ('Button', 'MenuItem')),
    'save as': (('save as',), ('Button', 'MenuItem')),
    'open': (('open',), ('Button', 'MenuItem')),
    'close': (('close',), ('Button', 'MenuItem')),
    'cancel': (('cancel',), ('Button', 'MenuItem')),
    'ok': (('ok',), ('Button',)),
    'apply': (('apply',), ('Button',)),
    'delete': (('delete', 'remove'), ('Button', 'MenuItem')),
    'rename': (('rename',), ('Button', 'MenuItem')),
    'copy': (('copy',), ('Button', 'MenuItem')),
    'paste': (('paste',), ('Button', 'MenuItem')),
    'cut': (('cut',), ('Button', 'MenuItem')),
    'undo': (('undo',), ('Button', 'MenuItem')),
    'redo': (('redo',), ('Button', 'MenuItem')),
    'find': (('find',), ('Edit', 'Button', 'MenuItem')),
    'search': (('search',), ('Edit', 'Button', 'MenuItem')),
    'print': (('print',), ('Button', 'MenuItem')),
    'file name': (('file name', 'filename'), ('Edit',)),
    'filename': (('file name', 'filename'), ('Edit',)),
    'file': (('file',), ('Menu', 'MenuItem', 'MenuBar')),
    'edit': (('edit',), ('Menu', 'MenuItem', 'Edit')),
    'view': (('view',), ('Menu', 'MenuItem')),
    'help': (('help',), ('Button', 'MenuItem')),
    'back': (('back',), ('Button',)),
    'next': (('next',), ('Button',)),
    'done': (('done',), ('Button',)),
    'yes': (('yes',), ('Button',)),
    'no': (('no',), ('Button',)),
    'text': (('text',), ('Edit', 'Document')),
    'document': (('document',), ('Edit', 'Document')),
    'address': (('address',), ('Edit', 'Document')),
    'status': (('status',), ('Text', 'StatusBar')),
    # Tamil names for the same controls.
    'சேமி': (('save', 'சேமி'), ('Button', 'MenuItem')),
    'திற': (('open', 'திற'), ('Button', 'MenuItem')),
    'மூடு': (('close', 'மூடு'), ('Button', 'MenuItem')),
    'ரத்து': (('cancel', 'ரத்து'), ('Button', 'MenuItem')),
    'கோப்பு': (('file', 'கோப்பு'), ('Menu', 'MenuItem')),
    'பெயர்': (('file name', 'பெயர்'), ('Edit',)),
    'தேர்வு': (('checkbox', 'தேர்வு'), ('CheckBox',)),
    'பொத்தான்': (('button', 'பொத்தான்'), ('Button', 'MenuItem')),
}

#: Words that carry no meaning for a target, in English and in Tanglish.
FILLERS: frozenset[str] = frozenset({
    'please', 'click', 'press', 'tap', 'select', 'choose', 'hit', 'activate',
    'give', 'need', 'want', 'make', 'take', 'bring', 'show', 'display', 'me',
    'my', 'i', 'we', 'you', 'your', 'could', 'would', 'should', 'can',
    'pannu', 'pannunga', 'pannudhu', 'pannuvenum', 'venum', 'venuma', 'enna',
    'epdi', 'eppo', 'iru', 'irukku', 'thooru', 'kannu', 'va', 'vaa', 'na',
    'naan', 'nee', 'naal', 'oru', 'kondu', 'podu', 'podunga', 'anuppu',
})

#: Articles that carry no meaning for a target.
ARTICLES: frozenset[str] = frozenset({'the', 'a', 'an'})

#: The ordinal words, and the number each one means.
ORDINALS: dict[str, int] = {
    'first': 1, '1st': 1, 'second': 2, '2nd': 2, 'third': 3, '3rd': 3,
    'fourth': 4, '4th': 4, 'fifth': 5, '5th': 5, 'last': -1,
}

#: How a description can point at a neighbour.
RELATIONS: tuple[str, ...] = (
    'next to', 'below', 'above', 'left of', 'right of', 'beside', 'near',
)

#: Words that exclude an element from the description. "The button that is not
#: Save" names one element by refusing another, and a grounding that returned
#: the refused element would be exactly the guess this module refuses to make.
NEGATIONS: tuple[str, ...] = ('not', 'isnt', 'except', 'excluding', 'other than')


@dataclass(frozen=True)
class Description:
    """A description, broken into the parts that can be matched."""

    raw: str
    phrase: str
    role: str | None = None
    container: str | None = None
    relation: tuple[str, str] | None = None
    ordinal: int | None = None
    #: The element the description refuses, when it refuses one.
    excluded: str = ''


@dataclass(frozen=True)
class Candidate:
    """One element of the tree, and how well it matched."""

    name: str
    control_type: str
    automation_id: str
    score: float
    enabled: bool
    path: tuple[int, ...]
    reasons: tuple[str, ...] = field(default_factory=tuple)

    def as_dict(self) -> dict[str, Any]:
        return {
            'name': self.name,
            'control_type': self.control_type,
            'automation_id': self.automation_id,
            'score': round(self.score, 4),
            'enabled': self.enabled,
            'path': list(self.path),
            'reasons': list(self.reasons),
        }


@dataclass(frozen=True)
class Grounding:
    """What the grounding decided, and why."""

    status: str
    description: str
    element: dict[str, Any] | None
    confidence: float
    candidates: tuple[Candidate, ...]
    reason: str

    def as_dict(self) -> dict[str, Any]:
        return {
            'status': self.status,
            'description': self.description,
            'element': self.element,
            'confidence': round(self.confidence, 4),
            'candidates': [candidate.as_dict() for candidate in self.candidates],
            'reason': self.reason,
        }


def parse_description(description: str) -> Description:
    """Break a description into the parts that can be matched."""
    raw = description or ''
    text = _normalise(raw)

    relation: tuple[str, str] | None = None
    for kind in RELATIONS:
        marker = f' {kind} '
        if marker in f' {text} ':
            head, _, tail = text.partition(marker)
            target = tail.strip()
            if target:
                relation = (kind, target)
                text = head.strip()
            break

    container: str | None = None
    if ' in ' in f' {text} ':
        head, _, tail = text.rpartition(' in ')
        if tail.strip():
            container = tail.strip()
            text = head.strip()

    excluded = ''
    for marker in NEGATIONS:
        padded = f' {text} '
        if f' {marker} ' in padded:
            head, _, tail = padded.partition(f' {marker} ')
            excluded = tail.strip()
            text = head.strip()
            break

    ordinal: int | None = None
    kept: list[str] = []
    for token in text.split():
        if token in ORDINALS and ordinal is None:
            ordinal = ORDINALS[token]
            continue
        kept.append(token)
    text = ' '.join(kept)

    role: str | None = None
    role_tokens: set[str] = set()
    for words, alternatives in sorted(ROLE_WORDS.items(), key=lambda item: -len(item[0])):
        for alternative in sorted(alternatives, key=len, reverse=True):
            tokens = alternative.split()
            if all(token in text.split() for token in tokens):
                role = words
                role_tokens = set(tokens)
                for token in tokens:
                    text = text.replace(token, ' ')
                break
        if role is not None:
            break
    if excluded:
        excluded = ' '.join(
            token for token in excluded.split() if token not in role_tokens
        ).strip()

    phrase = ' '.join(
        token for token in text.split() if token not in FILLERS
    ).strip()
    phrase = _strip_articles(phrase)
    if container:
        container = _strip_articles(container)

    return Description(
        raw=raw,
        phrase=phrase,
        role=role,
        container=container,
        relation=relation,
        ordinal=ordinal,
        excluded=excluded,
    )


def _walk(
    node: dict[str, Any], path: tuple[int, ...] = ()
) -> list[tuple[dict[str, Any], tuple[int, ...]]]:
    """Every node of the tree, in the order the accessibility tree reads."""
    found = [(node, path)]
    for index, child in enumerate(node.get('children') or []):
        found.extend(_walk(child, path + (index,)))
    return found


def _visible_tokens(node: dict[str, Any]) -> list[str]:
    """The words the owner can see on the element."""
    return [token.casefold() for token in _words(str(node.get('name') or ''))]


def _id_tokens(node: dict[str, Any]) -> list[str]:
    """The words of the element's automation id."""
    return [token.casefold() for token in _words(str(node.get('automation_id') or ''))]


def _rect(node: dict[str, Any]) -> dict[str, int] | None:
    """The element's rectangle, when the adapter measured one."""
    rect = node.get('rect')
    if not isinstance(rect, dict):
        return None
    if not all(key in rect for key in ('left', 'top', 'width', 'height')):
        return None
    try:
        return {key: int(rect[key]) for key in ('left', 'top', 'width', 'height')}
    except (TypeError, ValueError):
        return None


def _relation_bonus(
    kind: str,
    node: dict[str, Any],
    anchor: dict[str, Any],
    node_path: tuple[int, ...],
    anchor_path: tuple[int, ...],
) -> tuple[float, str]:
    """How well one element sits beside the element a relation names."""
    node_rect = _rect(node)
    anchor_rect = _rect(anchor)
    if node_rect and anchor_rect:
        same_row = abs(node_rect['top'] - anchor_rect['top']) <= max(
            node_rect['height'], anchor_rect['height']
        )
        if kind in ('next to', 'beside', 'near'):
            gap = max(
                node_rect['left'] - (anchor_rect['left'] + anchor_rect['width']),
                anchor_rect['left'] - (node_rect['left'] + node_rect['width']),
            )
            if same_row and gap <= NEIGHBOUR_GAP_PX:
                return WEIGHT_RELATION, f'it sits {kind} the named element'
            return -PENALTY_WRONG_PLACE, ''
        if kind == 'below' and node_rect['top'] >= anchor_rect['top'] + anchor_rect['height'] - 8:
            return WEIGHT_RELATION, 'it sits below the named element'
        if kind == 'above' and anchor_rect['top'] >= node_rect['top'] + node_rect['height'] - 8:
            return WEIGHT_RELATION, 'it sits above the named element'
        if kind == 'left of' and node_rect['left'] + node_rect['width'] <= anchor_rect['left'] + 8:
            return WEIGHT_RELATION, 'it sits to the left of the named element'
        if kind == 'right of' and anchor_rect['left'] + anchor_rect['width'] <= node_rect['left'] + 8:
            return WEIGHT_RELATION, 'it sits to the right of the named element'
        return -PENALTY_WRONG_PLACE, ''
    if node_path[:-1] == anchor_path[:-1]:
        return WEIGHT_NEIGHBOUR, 'it is a neighbour of the named element'
    return -PENALTY_WRONG_PLACE, ''


def _score(
    node: dict[str, Any],
    description: Description,
    *,
    anchor: dict[str, Any] | None,
    anchor_path: tuple[int, ...] | None,
    container_path: tuple[int, ...] | None,
    node_path: tuple[int, ...],
) -> tuple[float, list[str]]:
    """Score one element against the description, and say why."""
    reasons: list[str] = []
    score = 0.0
    visible = _visible_tokens(node)
    visible_text = ' '.join(visible)
    known = visible + _id_tokens(node)
    control_type = str(node.get('control_type') or '')
    phrase = description.phrase
    phrase_tokens = phrase.split()
    named = False

    if phrase_tokens and visible_text == phrase:
        score += WEIGHT_EXACT
        named = True
        reasons.append('the name matches the description')
    elif phrase_tokens and _contains(visible, phrase_tokens):
        score += WEIGHT_CONTAINS
        named = True
        reasons.append('the name contains the description')
    else:
        fragments = TERMS.get(phrase, ((), ()))[0]
        if not fragments:
            for term in phrase_tokens:
                if term in TERMS:
                    fragments = TERMS[term][0]
                    break
        hit = None
        for fragment in fragments:
            if fragment in known or _contains(known, fragment.split()):
                hit = fragment
                break
        if hit is not None:
            score += WEIGHT_SYNONYM
            named = True
            reasons.append(f'the name answers to the term {hit!r}')
        else:
            shared = set(phrase_tokens) & set(visible)
            if shared:
                score += WEIGHT_OVERLAP * len(shared) / len(phrase_tokens)
                reasons.append('the name shares words with the description')

    if description.role:
        allowed = ROLE_TYPES.get(description.role, ())
        if control_type in allowed:
            score += WEIGHT_ROLE
            reasons.append(f'it is a {description.role}')
        elif control_type:
            score -= PENALTY_WRONG_KIND_NAMED if named else PENALTY_WRONG_KIND
            reasons.append(f'it is not a {description.role}')

    if description.container:
        inside = (
            container_path is not None
            and node_path[:-1][:len(container_path)] == container_path
        )
        carries = description.container in visible_text or _contains(
            visible, description.container.split()
        )
        if inside or carries:
            score += WEIGHT_CONTAINER
            reasons.append('it sits inside the named container')

    if description.relation is not None and anchor is not None and anchor_path is not None:
        kind = description.relation[0]
        bonus, note = _relation_bonus(kind, node, anchor, node_path, anchor_path)
        score += bonus
        if note:
            reasons.append(note)

    return max(score, 0.0), reasons


def _anchor_for(
    nodes: list[tuple[dict[str, Any], tuple[int, ...]]],
    description: Description,
) -> tuple[dict[str, Any] | None, tuple[int, ...] | None]:
    """The element a relation points at, when there is one."""
    if description.relation is None:
        return None, None
    target = description.relation[1]
    target_tokens = target.split()
    for node, path in nodes:
        if target_tokens and _contains(_visible_tokens(node), target_tokens):
            return node, path
    return None, None


def _container_for(
    nodes: list[tuple[dict[str, Any], tuple[int, ...]]],
    description: Description,
) -> tuple[int, ...] | None:
    """The path of the container a description names, when there is one."""
    if not description.container:
        return None
    wanted = description.container.split()
    for node, path in nodes:
        if wanted and _contains(_visible_tokens(node), wanted):
            return path
    return None


def ground(tree: dict[str, Any], description: str) -> Grounding:
    """Ground a description in an observed accessibility tree.

    The tree is the one the adapter already produced; nothing is read from the
    screen here. The result is one of three statuses: grounded, when one
    element is clearly the best match; ambiguous, when two elements are close
    enough that the caller must choose; and not found, when nothing matched.
    """
    parsed = parse_description(description)
    nodes = _walk(tree)

    if not parsed.phrase and parsed.role is None and parsed.relation is None:
        return Grounding(
            status=STATUS_NOT_FOUND,
            description=parsed.raw,
            element=None,
            confidence=0.0,
            candidates=(),
            reason='the description names no element to look for',
        )

    anchor, anchor_path = _anchor_for(nodes, parsed)
    container_path = _container_for(nodes, parsed)
    floor = GROUNDING_FLOOR if parsed.phrase else GROUNDING_ROLE_FLOOR

    scored: list[tuple[float, dict[str, Any], tuple[int, ...], list[str]]] = []
    for node, path in nodes:
        if not node.get('enabled', True):
            # A disabled element cannot be acted on, so it is never a candidate.
            continue
        if parsed.excluded and _contains(
            _visible_tokens(node), parsed.excluded.split()
        ):
            # The description refuses this element by name.
            continue
        score, reasons = _score(
            node,
            parsed,
            anchor=anchor,
            anchor_path=anchor_path,
            container_path=container_path,
            node_path=path,
        )
        scored.append((score, node, path, reasons))

    scored.sort(key=lambda item: (-item[0], item[2]))
    best_score, best_node, best_path, best_reasons = scored[0]
    runner_up = scored[1][0] if len(scored) > 1 else 0.0

    def candidate(
        score: float, node: dict[str, Any], path: tuple[int, ...], reasons: list[str]
    ) -> Candidate:
        return Candidate(
            name=str(node.get('name') or ''),
            control_type=str(node.get('control_type') or ''),
            automation_id=str(node.get('automation_id') or ''),
            score=score,
            enabled=bool(node.get('enabled', True)),
            path=path,
            reasons=tuple(reasons),
        )

    def element_of(node: dict[str, Any], path: tuple[int, ...]) -> dict[str, Any]:
        return {
            'name': str(node.get('name') or ''),
            'control_type': str(node.get('control_type') or ''),
            'automation_id': str(node.get('automation_id') or ''),
            'path': list(path),
        }

    confidence = round(min(0.99, best_score / MAX_SCORE), 4)

    if best_score < floor:
        return Grounding(
            status=STATUS_NOT_FOUND,
            description=parsed.raw,
            element=None,
            confidence=confidence,
            candidates=tuple(
                candidate(score, node, path, reasons)
                for score, node, path, reasons in scored[:MAX_CANDIDATES]
                if score > 0.0
            ),
            reason='no element of the window matched the description',
        )

    if parsed.ordinal is not None:
        group = [item for item in scored if item[0] >= best_score - 0.05]
        index = parsed.ordinal - 1 if parsed.ordinal > 0 else len(group) - 1
        if not 0 <= index < len(group):
            return Grounding(
                status=STATUS_NOT_FOUND,
                description=parsed.raw,
                element=None,
                confidence=confidence,
                candidates=tuple(
                    candidate(score, node, path, reasons)
                    for score, node, path, reasons in scored[:MAX_CANDIDATES]
                    if score > 0.0
                ),
                reason=(
                    'the window does not hold the element the owner counted'
                ),
            )
        if 0 <= index < len(group):
            score, node, path, reasons = group[index]
            return Grounding(
                status=STATUS_GROUNDED,
                description=parsed.raw,
                element=element_of(node, path),
                confidence=round(min(0.99, score / MAX_SCORE), 4),
                candidates=tuple(
                    candidate(item[0], item[1], item[2], item[3])
                    for item in group[:MAX_CANDIDATES]
                    if item[0] > 0.0
                ),
                reason='the element the owner counted was chosen on purpose',
            )

    if runner_up and (best_score - runner_up) < GROUNDING_MARGIN:
        return Grounding(
            status=STATUS_AMBIGUOUS,
            description=parsed.raw,
            element=None,
            confidence=confidence,
            candidates=tuple(
                candidate(score, node, path, reasons)
                for score, node, path, reasons in scored[:MAX_CANDIDATES]
                if score > 0.0
            ),
            reason=(
                'two elements matched the description equally well, '
                'so the owner chooses'
            ),
        )

    return Grounding(
        status=STATUS_GROUNDED,
        description=parsed.raw,
        element=element_of(best_node, best_path),
        confidence=confidence,
        candidates=tuple(
            candidate(score, node, path, reasons)
            for score, node, path, reasons in scored[:MAX_CANDIDATES]
            if score > 0.0
        ),
        reason='; '.join(best_reasons) if best_reasons else 'the best match was chosen',
    )
