"""His own edits in the review («مراجعة الملف واستكماله»), as the eCTD stage applies them (page_edits.json, which the steps'
driver writes from what he chose in the page): a document's pages taken out or turned, a document taken out of its item, and a
document placed beside an item's own (pages moved from another document, or a file he added). Each edit is applied only to the
very document he edited — its file and its pages as they were — and is otherwise refused, said why. Made-up documents only."""
import hashlib
from pathlib import Path

import pikepdf
import pytest

from dossier_engine.combined import ectd
from dossier_engine.combined.common import pages_print

A = 'Alphamin (EX)'
SPEC = f'Module 3/3.2.S {A}/3.2.S.4 Control of drug substance/3.2.S.4.1 Specification.pdf'
NOM = f'Module 3/3.2.S {A}/3.2.S.1 General information/3.2.S.1.1 Nomenclature.pdf'
P1 = 'Module 3/3.2.P Examplin/3.2.P.1 Description and composition.pdf'
CO = 'Module 2/2.5 Clinical overview.pdf'
DOCS = [(CO, '2.5', '2.5 Clinical overview'), (NOM, '3.2.S.1.1', '3.2.S.1.1 Nomenclature'), (SPEC, '3.2.S.4.1', '3.2.S.4.1 Specification'),
        (P1, '3.2.P.1', '3.2.P.1 Description and composition')]


def made_pdf(path, n, marks=True, links=True):
    """A made-up PDF of n pages, each known by its width (300 + its number), with a bookmark to each page and, on the last page,
    a link to each other page."""
    pdf = pikepdf.new()
    for i in range(n):
        pdf.add_blank_page(page_size=(300 + i, 400))
    if marks:
        with pdf.open_outline() as ol:
            for i in range(n):
                ol.root.append(pikepdf.OutlineItem(f'Page {i + 1}', i))
    if links and n > 1:
        last = pdf.pages[-1]
        last.obj.Annots = pikepdf.Array([pdf.make_indirect(pikepdf.Dictionary(
            Type=pikepdf.Name.Annot, Subtype=pikepdf.Name.Link, Rect=[0, 0, 10, 10],
            Dest=pikepdf.Array([pdf.pages[i].obj, pikepdf.Name.Fit]))) for i in range(n - 1)])
    path.parent.mkdir(parents=True, exist_ok=True)
    pdf.save(path)
    return path


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def widths(path):
    with pikepdf.open(path) as pdf:
        return [int(p.mediabox[2]) for p in pdf.pages]


def turned(path):
    with pikepdf.open(path) as pdf:
        return [int(p.obj.get('/Rotate', 0)) for p in pdf.pages]


def marks(path):
    with pikepdf.open(path) as pdf, pdf.open_outline() as ol:
        pages = {p.obj.objgen: i for i, p in enumerate(pdf.pages)}
        return [(x.title, pages.get(x.destination[0].objgen)) for x in ol.root]


def links(path):
    with pikepdf.open(path) as pdf:
        pages = {p.obj.objgen: i for i, p in enumerate(pdf.pages)}
        return [pages.get(a.Dest[0].objgen) for p in pdf.pages for a in p.obj.get('/Annots') or []]


class Work:
    def __init__(self, root):
        self.root = root

    def load(self, name, default=None):
        return default


def builder(tmp_path, pe=None, docs=DOCS, sizes=None):
    """The eCTD stage over a made-up CTD folder (a real PDF for each document: 3 pages, or `sizes`), with his edits `pe`."""
    b = ectd.Builder.__new__(ectd.Builder)
    b.w, b.dec = Work(tmp_path / 'work'), {'names': {}}
    b.E = {'qos_xref': False, 'manufacturer': 'Example Maker', 'product': {'product-name': 'Examplin'}, 'product_folder': 'examplin',
           'substances': {A: {'folder': 'alphamin-ex', 'substance': 'alphamin', 'manufacturer': 'Maker A'}}}
    b.docs = [{'path': p, 'ctd': c, 'title': t, 'pages': [10 * i + 1, 10 * i + 2, 10 * i + 3]} for i, (p, c, t) in enumerate(docs)]
    b.by_path = {d['path']: d for d in b.docs}
    b.folder, b.fixed, b.built, b.built_out, b.leaves, b.left_out = tmp_path / 'ctd', {}, [], [], [], {}
    for d in b.docs:
        if not (b.folder / d['path']).exists():
            made_pdf(b.folder / d['path'], (sizes or {}).get(d['path'], 3))
    b.folders, b.files = ectd.app4()
    b.statement_only = lambda d: None
    b.given([])
    if pe is not None:
        b.page_edits(pe)
    b.decide_left_out()
    b.build_leaves()
    b.take_out()
    return b


def spec(b, path, keep, rot=None, n=3):
    return {'sha': sha(b.folder / path), 'n': n, 'keep': keep, 'rot': rot or {}}


def test_with_no_edit_of_his_the_leaves_are_as_they_were_and_each_has_its_key(tmp_path):
    b = builder(tmp_path)
    assert [l['key'] for l in b.leaves] == [CO, NOM, SPEC, P1] and b.left_out == {} and b.edits_out == {}
    assert builder(tmp_path, {}).leaves == b.leaves                           # an empty page_edits.json changes nothing


def test_pages_he_took_out_and_turned_are_so_in_the_document_written_and_its_bookmarks_and_links_go_with_them(tmp_path):
    b = builder(tmp_path)
    b.specs = {SPEC: spec(b, SPEC, [0, 2], {'2': 90})}
    src = b.folder / SPEC
    e = b.edit_for(SPEC, src, None, 'm3/x/specification.pdf')
    out = tmp_path / 'out.pdf'
    b.put_pdf(src, out, title='Specification', edit=e)
    assert widths(out) == [300, 302] and turned(out) == [0, 90]
    assert marks(out) == [('Page 1', 0), ('Page 3', 1)]                   # the bookmark to the page taken out is gone
    assert links(out) == [0]                                               # the link to it too
    assert b.edits_out[SPEC] == {'state': 'applied', 'why': None, 'hrefs': ['m3/x/specification.pdf'], 'removed': False}
    with pikepdf.open(out) as pdf:
        assert str(pdf.Root.PageMode) == '/UseOutlines' and pdf.docinfo['/Title'] == 'Specification'


def test_a_bookmark_to_a_page_taken_out_points_to_its_first_child_that_stays(tmp_path):
    src = tmp_path / 'chapters.pdf'
    pdf = pikepdf.new()
    for i in range(3):
        pdf.add_blank_page(page_size=(300 + i, 400))
    with pdf.open_outline() as ol:
        head = pikepdf.OutlineItem('Chapter', 0)
        head.children.append(pikepdf.OutlineItem('Section', 1))
        ol.root.append(head)
    pdf.save(src)
    b = builder(tmp_path)
    b.specs = {'chapters.pdf': {'sha': sha(src), 'n': 3, 'keep': [1, 2], 'rot': {}}}
    b.w = Work(tmp_path)
    out = tmp_path / 'out.pdf'
    b.put_pdf(src, out, edit=b.edit_for('chapters.pdf', src, None, 'x.pdf'))
    with pikepdf.open(out) as o, o.open_outline() as ol:
        assert [x.title for x in ol.root] == ['Chapter'] and ol.root[0].destination[0].objgen == o.pages[0].obj.objgen
        assert [x.title for x in ol.root[0].children] == ['Section']


def test_in_module_1_his_edit_is_of_the_pages_placed_there(tmp_path):
    """A Module 1 document placed without its heading-only pages: his places are among the pages placed, not the file's."""
    b = builder(tmp_path, sizes={P1: 5})
    src = b.folder / P1
    b.specs = {P1: {'sha': sha(src), 'n': 3, 'keep': [0, 2], 'rot': {'0': 270}}}
    out = tmp_path / 'm1.pdf'
    b.put_pdf(src, out, [1, 2, 4], 'Mock-up', b.edit_for(P1, src, 3, 'm1/eg/x.pdf'))
    assert widths(out) == [301, 304] and turned(out) == [270, 0]


@pytest.mark.parametrize('change, why', [
    (lambda s: s.update(sha='0' * 64), 'its file is not the one he edited'),
    (lambda s: s.update(n=4), 'its pages are not the ones he edited (3 now, 4 then)'),
    (lambda s: s.update(keep=[2, 0]), 'the pages he kept are not pages of it'),
    (lambda s: s.update(keep=[0, 3]), 'the pages he kept are not pages of it'),
    (lambda s: s.update(keep=[0, True]), 'the pages he kept are not pages of it'),
    (lambda s: s.update(rot={'1': 45}), 'a page he turned is not a page of it, or not by a quarter turn'),
    (lambda s: s.update(rot={'3': 90}), 'a page he turned is not a page of it, or not by a quarter turn'),
])
def test_an_edit_made_on_another_document_or_another_version_of_it_is_refused_and_said_why(tmp_path, change, why):
    b = builder(tmp_path)
    s = spec(b, SPEC, [0, 2], {'0': 180})
    change(s)
    b.specs = {SPEC: s}
    out = tmp_path / 'out.pdf'
    b.put_pdf(b.folder / SPEC, out, edit=b.edit_for(SPEC, b.folder / SPEC, None, 'x.pdf'))
    assert widths(out) == [300, 301, 302] and turned(out) == [0, 0, 0]       # written as it is
    assert b.edits_out[SPEC] == {'state': 'refused', 'why': why, 'hrefs': [], 'removed': False}


def test_a_document_he_took_out_of_its_item_leaves_the_sequence_said_why_and_the_others_stay(tmp_path):
    was = builder(tmp_path)
    b = builder(tmp_path, {'specs': {NOM: spec(was, NOM, [])}})
    assert [l['key'] for l in b.leaves] == [CO, SPEC, P1]
    assert [l for l in b.leaves] == [l for l in was.leaves if l['key'] != NOM]
    assert b.left_out == {NOM: ectd.REMOVED} and b.edits_out[NOM]['removed'] is True
    stale = builder(tmp_path, {'specs': {NOM: dict(spec(was, NOM, []), n=2)}})        # made on another version: it stays
    assert [l['key'] for l in stale.leaves] == [CO, NOM, SPEC, P1] and stale.left_out == {} and stale.edits_out[NOM]['state'] == 'refused'


def test_a_module_1_document_he_took_out_leaves_module_1(tmp_path):
    b = builder(tmp_path)
    src = b.folder / P1
    other = made_pdf(tmp_path / 'work' / 'supplied' / 'm1-35.pdf', 2)
    b.m1 = [('m1-3-2-mockup', None, '13-pi/132-mockup/mockup.pdf', 'Mock-up', src, [31, 33], P1),
            ('m1-2-3-1', None, '12-adm/coa.pdf', 'CoA', other, None, None)]
    b.specs = {P1: {'sha': sha(src), 'n': 2, 'keep': [], 'rot': {}}, 'supplied/m1-35.pdf': {'sha': sha(other), 'n': 2, 'keep': [], 'rot': {}}}
    b.take_out(m1=True)
    assert b.m1 == [] and b.left_out == {P1: ectd.REMOVED}
    assert {k: v['removed'] for k, v in b.edits_out.items()} == {P1: True, 'supplied/m1-35.pdf': True}


def test_a_document_he_placed_beside_an_items_own_is_placed_at_its_heading_under_a_name_of_its_own(tmp_path):
    moved = made_pdf(tmp_path / 'work' / 'edits' / 'moved-1.pdf', 1)
    pe = {'extra': [{'item': 'P-01', 'node': '3.2.P.1', 'title': 'Description and composition', 'pdf': 'edits/moved-1.pdf',
                     'sha': sha(moved), 'why': 'moved'},
                    {'item': 'P-01', 'node': '3.2.P.1', 'title': 'Gone', 'pdf': 'edits/none.pdf', 'why': 'added'},
                    {'item': 'P-01', 'node': '3.2.P.1', 'title': 'Changed', 'pdf': 'edits/moved-1.pdf', 'sha': '1' * 64, 'why': 'added'},
                    {'item': 'X-01', 'node': '9.9', 'title': 'Nowhere', 'pdf': 'edits/moved-1.pdf', 'why': 'added'}]}
    b = builder(tmp_path, pe)
    at = next(l for l in b.leaves if l['key'] == P1)
    mine = [l for l in b.leaves if l['source'] == str(moved)]
    assert len(mine) == 1 and mine[0]['folder'] == at['folder'] and mine[0]['file'] == at['file'][:-4] + '-2.pdf'
    assert mine[0]['note'] == ectd.EXTRA_NOTE['moved'] and mine[0]['key'] == 'edits/moved-1.pdf' and mine[0]['doc'] is None
    assert b.extra_out == [{'item': 'P-01', 'node': '3.2.P.1', 'title': 'Gone', 'why': 'its file is not there'},
                           {'item': 'P-01', 'node': '3.2.P.1', 'title': 'Changed', 'why': 'its file is not the one he chose'},
                           {'item': 'X-01', 'node': '9.9', 'why': 'no eCTD folder for this heading'}]
    assert b.built_out == [] and [l['key'] for l in b.leaves if l['doc']] == [CO, NOM, SPEC, P1]



def moved(b, pages, rot=None, path=SPEC, n=3, xid='e1', **over):
    return dict({'id': xid, 'item': 'P-01', 'node': '3.2.P.1', 'title': 'Pages moved', 'from': path, 'sha': sha(b.folder / path), 'n': n,
                 'keep': pages, 'rot': rot or {}, 'why': 'moved'}, **over)


def test_pages_he_moved_to_another_item_are_made_from_their_document_as_he_left_them_and_placed_beside_its_own(tmp_path):
    was = builder(tmp_path)
    b = builder(tmp_path, {'specs': {SPEC: spec(was, SPEC, [0])}, 'extra': [moved(was, [1, 2], {'2': 90})]})
    made = tmp_path / 'work' / 'edits' / 'e1.pdf'
    assert widths(made) == [301, 302] and turned(made) == [0, 90]
    assert links(made) == [0]                    # the link to a page he moved stays (to its new place); the one to a page left goes
    at = next(l for l in b.leaves if l['key'] == P1)
    mine = [l for l in b.leaves if l['source'] == str(made)]
    assert len(mine) == 1 and mine[0]['key'] == 'edits/e1.pdf' and (mine[0]['folder'], mine[0]['file']) == (at['folder'], 'pages-moved.pdf')
    assert mine[0]['note'] == ectd.EXTRA_NOTE['moved'] and b.extra_out == []
    first = made.read_bytes()
    builder(tmp_path, {'specs': {SPEC: spec(was, SPEC, [0])}, 'extra': [moved(was, [1, 2], {'2': 90})]})
    assert made.read_bytes() == first            # made again the same, byte for byte: an edit of his on it stays his


@pytest.mark.parametrize('over, why', [
    ({'sha': '0' * 64}, 'its file is not the one he edited'),
    ({'n': 4}, 'its pages are not the ones he edited (3 now, 4 then)'),
    ({'keep': []}, 'the pages he moved are not pages of it'),
    ({'keep': [2, 1]}, 'the pages he moved are not pages of it'),
    ({'rot': {'1': 45}}, 'a page he turned is not a page of it, or not by a quarter turn'),
])
def test_pages_moved_from_another_version_of_their_document_are_refused_said_why_and_nothing_is_placed(tmp_path, over, why):
    was = builder(tmp_path)
    stale = tmp_path / 'work' / 'edits' / 'e1.pdf'
    made_pdf(stale, 1)                            # what an earlier run made: gone with the refusal
    b = builder(tmp_path, {'extra': [moved(was, [1, 2], **over)]})
    assert b.extra_out == [{'item': 'P-01', 'node': '3.2.P.1', 'title': 'Pages moved', 'why': why, 'id': 'e1'}]
    assert not any(l['source'] == str(stale) for l in b.leaves) and not stale.exists()


def test_pages_moved_from_a_document_not_in_the_sequence_wait_for_module_1_then_are_refused(tmp_path):
    was = builder(tmp_path)
    b = builder(tmp_path, {'extra': [moved(was, [0], path=SPEC, xid='e2', **{'from': 'supplied/none.pdf'})]})
    assert b.extra_out == [] and any(l['key'] == 'edits/e2.pdf' for l in b.leaves)     # Module 1 may hold it: not yet judged
    b.m1 = []
    b.take_out(m1=True)
    assert b.extra_out == [{'item': 'P-01', 'node': '3.2.P.1', 'title': 'Pages moved', 'why': 'the document he moved them from is not in the sequence',
                            'id': 'e2'}]
    assert not any(l['key'] == 'edits/e2.pdf' for l in b.leaves)


def test_pages_moved_from_a_module_1_document_are_its_pages_placed_there(tmp_path):
    b = builder(tmp_path)
    mock = 'Module 1/1.3.2 Mock-up.pdf'
    src = made_pdf(b.folder / mock, 5)
    b.by_path[mock] = {'path': mock, 'ctd': '1.3.2', 'title': 'Mock-up', 'pages': [11, 12, 13, 24, 25]}
    b.extra = [{'item': 'S-04', 'node': '3.2.S.4.1', 'title': 'Pages moved', 'pdf': str(tmp_path / 'work' / 'edits' / 'e3.pdf'), 'extra': 'moved',
                'id': 'e3', 'from': {'key': mock, 'sha': sha(src), 'n': 3, 'keep': [2], 'rot': {'2': 180}}}]
    b.m1 = [('m1-3-2-mockup', None, '13-pi/132-mockup/mockup.pdf', 'Mock-up', src, [12, 13, 25], mock)]
    b.take_out(m1=True)
    made = tmp_path / 'work' / 'edits' / 'e3.pdf'
    assert widths(made) == [304] and turned(made) == [180] and b.extra_out == []


def test_the_ctd_copy_says_which_file_of_the_sequence_each_of_its_documents_is(tmp_path):
    from dossier_engine.combined.ctdzip import copied_from
    seq = tmp_path / 'seq' / '0000'
    files = {'S-04': [{'file': str(seq / 'm3' / 'spec.pdf'), 'title': 'Spec'}, {'file': str(seq / 'm3' / 'spec-2.pdf'), 'title': 'Spec'}],
             'P-01': [{'file': str(seq / 'm3' / 'p1.pdf'), 'title': 'Composition'}], 'X': [{'file': str(tmp_path / 'elsewhere.pdf')}]}
    plan = {'S-04': ['Module 3/04 Spec-1.pdf', 'Module 3/04 Spec-2.pdf'], 'P-01': ['Module 3/07 P.1.pdf'], 'X': ['Module 3/x.pdf']}
    assert copied_from(plan, files, 'Examplin', seq) == {'Examplin/Module 3/04 Spec-1.pdf': 'm3/spec.pdf',
                                                         'Examplin/Module 3/04 Spec-2.pdf': 'm3/spec-2.pdf',
                                                         'Examplin/Module 3/07 P.1.pdf': 'm3/p1.pdf'}


def ocr_layer(path, name):
    """An invisible text layer over each page as OCRmyPDF lays it: a form of its own, drawn from the page under a name made up each time."""
    with pikepdf.open(path, allow_overwriting_input=True) as pdf:
        for i, page in enumerate(pdf.pages):
            form = pdf.make_stream(b'BT 3 Tr /F1 9 Tf 10 10 Td (made-up words) Tj ET', Type=pikepdf.Name.XObject, Subtype=pikepdf.Name.Form,
                                   BBox=[0, 0, 300, 400])
            page.add_resource(form, pikepdf.Name.XObject, pikepdf.Name(f'/OCR-{name}{i}'))
            page.contents_add(f'q 1 0 0 1 0 0 cm /OCR-{name}{i} Do Q'.encode(), prepend=False)
        pdf.save(path)
    return path


def made_again(path):
    """The same pages written again (on another machine, or after a restore): another file — its ID, its title."""
    with pikepdf.open(path, allow_overwriting_input=True) as pdf:
        pdf.docinfo['/Title'] = 'Made again'
        pdf.save(path)
    return path


def test_what_pages_show_is_the_same_when_they_are_written_again_and_another_when_one_of_them_changes(tmp_path):
    one = ocr_layer(made_pdf(tmp_path / 'one.pdf', 3), 'Kv9HkJg')
    two = ocr_layer(made_pdf(tmp_path / 'two.pdf', 3), 'O_d82YB')          # made again: another file, another name for its text layer
    assert sha(one) != sha(two) and pages_print(one) == pages_print(two)

    def changed(how):
        p = tmp_path / f'{how}.pdf'
        with pikepdf.open(one) as pdf:
            if how == 'turned':
                pdf.pages[1].rotate(90, relative=True)
            elif how == 'out':
                del pdf.pages[1]
            elif how == 'drawn':
                pdf.pages[1].contents_add(b'0 0 m 10 10 l S', prepend=False)
            else:
                pdf.pages[1].mediabox = [0, 0, 300, 401]
            pdf.save(p)
        return pages_print(p)
    assert len({pages_print(one), changed('turned'), changed('out'), changed('drawn'), changed('size')}) == 5


@pytest.mark.parametrize('over, state', [({}, 'applied'), ({'pfp': None}, 'refused'), ({'pfp': '0' * 64}, 'refused')])
def test_his_edit_of_a_document_made_again_with_the_same_pages_applies_and_not_of_one_whose_pages_differ(tmp_path, over, state):
    """A document made again — on another machine, or after a restore — is another file showing the same pages: his edit of it
    applies by what its pages show (common.pages_print). Not when they show something else, nor for an edit kept without it."""
    b = builder(tmp_path)
    src = b.folder / SPEC
    s = {**spec(b, SPEC, [0, 2], {'0': 180}), 'pfp': pages_print(src), **over}
    made_again(src)
    assert sha(src) != s['sha']
    b.specs = {SPEC: s}
    out = tmp_path / 'out.pdf'
    b.put_pdf(src, out, edit=b.edit_for(SPEC, src, None, 'x.pdf'))
    assert b.edits_out[SPEC]['state'] == state
    assert (widths(out), turned(out)) == (([300, 302], [180, 0]) if state == 'applied' else ([300, 301, 302], [0, 0, 0]))


def test_pages_moved_from_a_document_made_again_with_the_same_pages_are_placed(tmp_path):
    was = builder(tmp_path)
    m = moved(was, [1, 2], {'2': 90}, pfp=pages_print(was.folder / SPEC))
    made_again(was.folder / SPEC)
    b = builder(tmp_path, {'extra': [m]})
    made = tmp_path / 'work' / 'edits' / 'e1.pdf'
    assert b.extra_out == [] and widths(made) == [301, 302] and turned(made) == [0, 90]
    assert any(l['key'] == 'edits/e1.pdf' for l in b.leaves)


@pytest.mark.parametrize('pages, placed', [('same', True), ('other', False)])
def test_a_file_he_added_made_pdf_again_with_the_same_pages_is_placed_and_not_one_whose_pages_differ(tmp_path, pages, placed):
    """A Word file of his made PDF again after a restore is another file showing the same pages: it is placed as his. Not a file
    whose pages show something else."""
    mine = made_pdf(tmp_path / 'work' / 'edits' / 'g-1.pdf', 2)
    x = {'id': 'g-1', 'item': 'P-01', 'node': '3.2.P.1', 'title': 'Annex', 'pdf': 'edits/g-1.pdf', 'sha': sha(mine),
         'pfp': pages_print(mine), 'why': 'added'}
    if pages == 'same':
        made_again(mine)
    else:
        made_pdf(mine, 3)
    assert sha(mine) != x['sha']
    b = builder(tmp_path, {'extra': [x]})
    assert [l['key'] for l in b.leaves if l['source'] == str(mine)] == (['edits/g-1.pdf'] if placed else [])
    assert b.extra_out == ([] if placed else [{'item': 'P-01', 'node': '3.2.P.1', 'title': 'Annex', 'why': 'its file is not the one he chose'}])


def test_a_document_placed_at_a_heading_within_a_section_goes_in_that_sections_folder(tmp_path):
    """3.2.S.1.1, 3.2.P.3.1 …: headings the eCTD keeps within a section's folder (the substance's own, the product's). A document
    placed there — beside an item's own, or written for a missing item — goes in that folder, as the item's received documents do."""
    one = made_pdf(tmp_path / 'work' / 'edits' / 'g-1.pdf', 1)
    two = made_pdf(tmp_path / 'work' / 'edits' / 'g-2.pdf', 1)
    pe = {'extra': [{'id': 'g-1', 'item': 'S-01', 'node': '3.2.S.1.1', 'title': 'Annex one', 'substance': A, 'pdf': 'edits/g-1.pdf',
                     'sha': sha(one), 'why': 'added'},
                    {'id': 'g-2', 'item': 'P-03', 'node': '3.2.P.3.1', 'title': 'Annex two', 'pdf': 'edits/g-2.pdf', 'sha': sha(two), 'why': 'added'}]}
    b = builder(tmp_path, pe)
    at = {l['key']: (l['folder'], l['code']) for l in b.leaves if l['key'] in ('edits/g-1.pdf', 'edits/g-2.pdf')}
    nom = next(l for l in b.leaves if l['key'] == NOM)
    assert b.extra_out == [] and at == {'edits/g-1.pdf': (nom['folder'], '3.2.S.1.1'),
                                        'edits/g-2.pdf': ('m3/32-body-data/32p-drug-prod/examplin/32p3-manuf', '3.2.P.3.1')}
    assert nom['folder'] == 'm3/32-body-data/32s-drug-sub/alphamin-ex/32s1-gen-info'
