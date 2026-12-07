"""Grounding: a description becomes one element, or a refusal.

Every case runs against a tree written in the test, so nothing here reads a
screen, a window or a clipboard.
"""

from __future__ import annotations

from jarvis.control.grounding import (
    GROUNDING_FLOOR,
    STATUS_AMBIGUOUS,
    STATUS_GROUNDED,
    STATUS_NOT_FOUND,
    ground,
    parse_description,
)


def _node(name: str, control_type: str, automation_id: str = '', *, rect=None, children=(), enabled=True):
    return {
        'name': name,
        'control_type': control_type,
        'automation_id': automation_id,
        'enabled': enabled,
        'rect': rect,
        'children': list(children),
    }


def _notepad_tree():
    return _node('Untitled - Notepad', 'Window', 'notepad', children=[
        _node('File', 'Menu', 'menufile', children=[
            _node('Save', 'MenuItem', 'mi_save'),
            _node('Save As...', 'MenuItem', 'mi_saveas'),
            _node('Exit', 'MenuItem', 'mi_exit'),
        ]),
        _node('Toolbar', 'ToolBar', 'toolbar', children=[
            _node('Save', 'Button', 'btn_save'),
            _node('Print', 'Button', 'btn_print'),
        ]),
        _node('Text editor', 'Edit', 'document', rect={'left': 100, 'top': 120, 'width': 600, 'height': 160}),
        _node('File name:', 'Edit', 'edit_filename', rect={'left': 380, 'top': 300, 'width': 50, 'height': 20}),
        _node('OK', 'Button', 'btn_ok', rect={'left': 250, 'top': 300, 'width': 60, 'height': 24}),
        _node('Cancel', 'Button', 'btn_cancel', rect={'left': 450, 'top': 300, 'width': 70, 'height': 24}),
    ])


def test_the_description_is_broken_into_the_parts_that_can_be_matched():
    parsed = parse_description('the Save button in the toolbar')
    assert parsed.phrase == 'save'
    assert parsed.role == 'button'
    assert parsed.container == 'toolbar'

    parsed = parse_description('the second menu item')
    assert parsed.role == 'menu item'
    assert parsed.ordinal == 2

    parsed = parse_description('the field next to Cancel')
    assert parsed.relation == ('next to', 'cancel')

    parsed = parse_description('click the save button')
    assert parsed.phrase == 'save'


def test_a_tamil_description_is_read_in_tamil():
    parsed = parse_description('சேமி பொத்தான்')
    assert parsed.phrase == 'சேமி'
    assert parsed.role == 'button'


def test_an_exact_name_is_grounded():
    result = ground(_notepad_tree(), 'the print button')
    assert result.status == STATUS_GROUNDED
    assert result.element is not None
    assert result.element['name'] == 'Print'
    assert result.element['automation_id'] == 'btn_print'
    assert 0.0 < result.confidence <= 1.0


def test_the_kind_of_the_element_is_respected():
    """A menu item and a button are not the same element."""
    result = ground(_notepad_tree(), 'the save button')
    assert result.status == STATUS_GROUNDED
    assert result.element is not None
    assert result.element['control_type'] == 'Button'
    assert result.element['automation_id'] == 'btn_save'


def test_two_elements_that_match_alike_are_refused_rather_than_guessed():
    tree = _node('Dialog', 'Window', 'dlg', children=[
        _node('OK', 'Button', 'btn_ok'),
        _node('Cancel', 'Button', 'btn_cancel'),
    ])
    result = ground(tree, 'the button')
    assert result.status == STATUS_AMBIGUOUS
    assert result.element is None
    assert {candidate.name for candidate in result.candidates} == {'OK', 'Cancel'}
    assert all(candidate.control_type == 'Button' for candidate in result.candidates)


def test_nothing_is_grounded_when_nothing_matches():
    result = ground(_notepad_tree(), 'a purple aeroplane')
    assert result.status == STATUS_NOT_FOUND
    assert result.element is None
    assert result.confidence == 0.0


def test_an_ordinal_chooses_the_element_the_owner_counted():
    result = ground(_notepad_tree(), 'the second button')
    assert result.status == STATUS_GROUNDED
    assert result.element is not None
    assert result.element['name'] == 'Print'


def test_a_neighbour_is_found_by_where_it_sits():
    result = ground(_notepad_tree(), 'the field next to Cancel')
    assert result.status == STATUS_GROUNDED
    assert result.element is not None
    assert result.element['name'] == 'File name:'


def test_the_container_narrows_the_search():
    result = ground(_notepad_tree(), 'the Save button in the toolbar')
    assert result.status == STATUS_GROUNDED
    assert result.element is not None
    assert result.element['automation_id'] == 'btn_save'


def test_the_automation_id_is_a_name_too():
    result = ground(_notepad_tree(), 'the document field')
    assert result.status == STATUS_GROUNDED
    assert result.element is not None
    assert result.element['automation_id'] == 'document'


def test_a_tamil_description_grounds_the_same_element():
    result = ground(_notepad_tree(), 'சேமி பொத்தான்')
    assert result.status == STATUS_GROUNDED
    assert result.element is not None
    assert result.element['automation_id'] == 'btn_save'


def test_a_disabled_element_is_not_grounded():
    tree = _node('Dialog', 'Window', 'dlg', children=[
        _node('Save', 'Button', 'btn_save', enabled=False),
        _node('Cancel', 'Button', 'btn_cancel'),
    ])
    result = ground(tree, 'the save button')
    assert result.element is None or result.element['automation_id'] != 'btn_save'


def test_a_refused_element_is_never_grounded():
    """"the button that is not Save" must not answer with Save."""
    result = ground(_notepad_tree(), 'the button that is not Save')
    assert result.element is None
    assert result.status == STATUS_NOT_FOUND
    assert all(
        candidate.automation_id != 'btn_save' for candidate in result.candidates
    )


def test_an_ordinal_that_counts_past_the_end_refuses():
    tree = _node('Dialog', 'Window', 'dlg', children=[_node('OK', 'Button', 'btn_ok')])
    result = ground(tree, 'the second button')
    assert result.status == STATUS_NOT_FOUND
    assert result.element is None
    assert 'counted' in result.reason


def test_the_score_never_leaves_the_documented_range():
    result = ground(_notepad_tree(), 'the save button')
    assert result.confidence <= 1.0
    for candidate in result.candidates:
        assert candidate.score >= 0.0
        assert candidate.score >= GROUNDING_FLOOR - 0.5
