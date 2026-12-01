"""The made-up dossier run as a work session runs it (desk/WORKER.md §4), with the first assessment in the middle (his words of
1/12: «لازم في أول الموضوع يحصل تقييم للملف … وتدي اليوزر فرصه يراجعك»): the stages up to the checks, Claude's first two
tasks (the documents, the product: the case decided), the assessment that waits for his review, his word on items, his
approval, the three other tasks and the rest of the stages. At each step the record the page gets after the database's merge:
what waits, what runs, the assessment's state — and the marks that remove what a record no longer has."""
import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
APP = HERE.parent
sys.path.insert(0, str(APP / 'engine'))
sys.path.insert(0, str(HERE))

from dossier_engine.combined import decide  # noqa: E402
from dossier_engine.combined.common import Work  # noqa: E402

import combined_fixture  # noqa: E402
from test_decide import NEED, SCRIPT  # noqa: E402
from test_decide_tool import cli, refusal  # noqa: E402
from test_desk_worker import patch, wk  # noqa: E402

pytestmark = pytest.mark.skipif(bool(NEED), reason=f'tools missing: {NEED}')
GONE = {'__delete__': True}


def task(w, name):
    """One of Claude's tasks through the decide tool, as the session sends it."""
    assert cli(w, 'brief', name)[0] == 0
    for turn in SCRIPT[name]:
        for tool, inp in turn:
            if tool == 'finish':
                code, out = cli(w, 'finish', name, inp['summary'])
                if code and refusal(out).startswith('Not finished:'):
                    code, out = cli(w, 'finish', name, inp['summary'])
                assert code == 0, out
            else:
                cli(w, 'call', name, tool, json.dumps(inp, ensure_ascii=False))


def handed(w):
    return json.loads((Path(w) / 'desk' / 'patch.json').read_text(encoding='utf-8'))


@pytest.fixture(scope='module')
def gate(tmp_path_factory):
    root = tmp_path_factory.mktemp('desk-gate')
    combined_fixture.build(root / 'received')
    w = Work(root / 'work')
    seen = {}
    assert wk('start', w.root, 'session_gate')[0] == 0
    for s in ('read', 'repeats', 'ocr', 'split', 'assemble', 'checks'):
        code, out = wk('stage', w.root, s, *([root / 'received'] if s == 'read' else []))
        assert code == 0, out
    task(w, 'documents')
    assert wk('mark', w.root, 'decide', 'running', 'المنتج والطلب')[0] == 0
    task(w, 'product')
    seen['before'] = patch(w.root)
    code, out = wk('assess', w.root)
    assert code == 0, out
    seen['assess'], seen['assess_handed'] = patch(w.root), handed(w.root)
    seen['notice'] = wk('notice', w.root, 'ملف للتجربة')[1].strip()
    assert wk('choice', w.root, 'M1-02', 'have', 'في الملف المجمّع ص 12')[0] == 0
    assert wk('choice', w.root, 'M1-01', 'request')[0] == 0
    assert wk('model', w.root)[0] == 0
    seen['choices'] = patch(w.root)
    assert wk('assessed', w.root, 'راجعتُ البنود')[0] == 0
    seen['assessed'] = patch(w.root)
    for name in ('pi', 'review', 'sequence'):
        task(w, name)
    assert wk('mark', w.root, 'decide', 'done', 'اتُّخذت القرارات الخمس.')[0] == 0
    for s in ('fix', 'build', 'ectd', 'report'):
        code, out = wk('stage', w.root, s)
        assert code == 0, out
    assert wk('summary', w.root)[0] == 0
    seen['end'] = patch(w.root)
    return w, seen


def test_the_assessment_waits_with_the_case_decided(gate):
    _, seen = gate
    a = seen['assess']
    assert a['status'] == 'needs' and a['stages']['decide'] == 'needs' and a['stages']['fix'] == 'waiting'
    assert a['model']['assessment']['state'] == 'waiting' and not a['model']['first']           # the case decided, not a first list
    assert a['assessment']['state'] == 'waiting' and seen['assessed']['assessment']['state'] == 'done'   # the gate in the record itself
    kinds = {x['label']: x['value'] for x in a['model']['assessment']['type']}
    assert kinds['الدولة'] == 'مصر (EG)' and kinds['نوع التسجيل'] and kinds['نوع الطلب']
    counts = a['model']['assessment']['counts']
    assert counts['provide'] > 0 and counts['make'] > 0 and counts['exempt'] > 0 and sum(counts.values()) == a['model']['counts']['requirements']
    assert any(n.startswith('راجع التقييم الأولي') for n in a['needs']) and 'ينتظر مراجعتك' in a['headline']
    assert seen['before']['now']['state'] == 'running' and a['now']['state'] == 'needs'


def test_what_the_record_no_longer_has_goes_marked(gate):
    """«الآن» of a running stage has the stage and its name; once it waits, the record hands the database their removal."""
    _, seen = gate
    before, now = seen['before']['now'], seen['assess_handed']['now']
    assert {'stage', 'what'} <= set(before) and now['stage'] == GONE and now['what'] == GONE and now['state'] == 'needs'


def test_his_word_on_items_while_it_waits_and_his_approval(gate):
    _, seen = gate
    items = {i['slot']: i for g in seen['choices']['model']['modules'] for i in g['items']}
    assert items['M1-02']['tri'] == 'have' and items['M1-02']['claimed'] and items['M1-01']['tri'] == 'provide'
    assert seen['choices']['status'] == 'needs' and seen['choices']['model']['assessment']['state'] == 'waiting'
    done = seen['assessed']
    assert done['status'] == 'running' and done['stages']['decide'] == 'running'
    assert done['model']['assessment']['state'] == 'done' and done['model']['assessment']['note'] == 'راجعتُ البنود'
    assert not any(n.startswith('راجع التقييم الأولي') for n in done['needs'])


def test_the_run_goes_on_to_the_end_with_his_word_kept(gate):
    _, seen = gate
    end = seen['end']
    assert all(end['stages'][s] == 'done' for s in ('decide', 'fix', 'build', 'ectd', 'report'))
    assert end['model']['stage'] == 'report' and end['model']['assessment']['state'] == 'done'
    items = {i['slot']: i for g in end['model']['modules'] for i in g['items']}
    assert items['M1-01']['tri'] == 'provide' and items['M1-01']['choice']['choice'] == 'request'
    assert items['M1-02']['choice']['choice'] == 'have'
    assert len(json.dumps(end, ensure_ascii=False).encode('utf-8')) < 170_000


def test_his_phone_says_the_assessment_waits_not_that_the_run_ended(gate):
    _, seen = gate
    assert seen['notice'] == 'ملف للتجربة: التقييم الأولي جاهز، ويقف العمل حتى تراجعه وتعتمده. التفاصيل في مكتب eBOX.'
