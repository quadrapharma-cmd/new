"""A file of his in the place of an item's received documents (build.py `supply --replace`, «استبدل مستنده»), as the eCTD stage
places it: at the place of the first of them — its heading, folder, name and attributes — the others left out and said why; a
document the substances share gives way only under the substance whose item it is. Made-up dossier: two substances, one shared
document, and a few more."""
from pathlib import Path

from dossier_engine.combined import ectd

A, B = 'Alphamin (EX)', 'Betadol (EX)'
SPEC_A = f'Module 3/3.2.S {A}/3.2.S.4 Control of drug substance/3.2.S.4.1 Specification.pdf'
SPEC_A2 = f'Module 3/3.2.S {A}/3.2.S.4 Control of drug substance/3.2.S.4.1 Specification (annex).pdf'
SPEC_B = f'Module 3/3.2.S {B}/3.2.S.4 Control of drug substance/3.2.S.4.1 Specification.pdf'
SHARED = 'Module 3/3.2.S Common to the substances/3.2.S.4.1 Specification - Annexure 1.pdf'
NOM_A = f'Module 3/3.2.S {A}/3.2.S.1 General information/3.2.S.1.1 Nomenclature.pdf'
P1 = 'Module 3/3.2.P Examplin/3.2.P.1 Description and composition.pdf'
CO = 'Module 2/2.5 Clinical overview.pdf'
DOCS = [(CO, '2.5', '2.5 Clinical overview'), (NOM_A, '3.2.S.1.1', '3.2.S.1.1 Nomenclature'), (SPEC_A, '3.2.S.4.1', '3.2.S.4.1 Specification'),
        (SPEC_A2, '3.2.S.4.1', '3.2.S.4.1 Specification (annex)'), (SPEC_B, '3.2.S.4.1', '3.2.S.4.1 Specification'),
        (SHARED, '3.2.S.4.1', '3.2.S.4.1 Specification - Annexure 1'), (P1, '3.2.P.1', '3.2.P.1 Description and composition')]


class Work:
    """The work folder, as far as these leaves read it: nothing kept."""
    root = Path('/made-up/work')

    def load(self, name, default=None):
        return default


def placed(*given, said=None, docs=DOCS):
    """The leaves as the eCTD stage places them, with these files of his (supplied rows); `said`: a document's statement-only
    reason (one that only says «not applicable»)."""
    b = ectd.Builder.__new__(ectd.Builder)
    b.w, b.dec = Work(), {'names': {}}
    b.E = {'qos_xref': False, 'manufacturer': 'Example Maker', 'product': {'product-name': 'Examplin'}, 'product_folder': 'examplin',
           'substances': {A: {'folder': 'alphamin-ex', 'substance': 'alphamin', 'manufacturer': 'Maker A'},
                          B: {'folder': 'betadol-ex', 'substance': 'betadol', 'manufacturer': 'Maker B'}}}
    b.docs = [{'path': p, 'ctd': c, 'title': t, 'pages': [i + 1]} for i, (p, c, t) in enumerate(docs)]
    b.by_path = {d['path']: d for d in b.docs}
    b.folder, b.fixed, b.built, b.built_out, b.leaves, b.left_out = Path('/made-up/ctd'), {}, [], [], [], {}
    b.folders, b.files = ectd.app4()
    b.statement_only = lambda d: (said or {}).get(d['path'])
    b.given([dict({'node': '3.2.S.4.1', 'title': 'Specification', 'state': 'ready'}, **x) for x in given])
    b.decide_left_out()
    b.build_leaves()
    return b


def where(b):
    return [(l['code'], l['folder'], l['file'], l['doc'] or Path(l['source']).name) for l in b.leaves]


def test_with_no_file_of_his_in_a_documents_place_the_leaves_are_as_they_were():
    b = placed()
    assert b.left_out == {} and b.built_out == [] and b.swap_at == set()
    assert [x[3] for x in where(b)] == [CO, NOM_A, SPEC_A, SHARED, SPEC_A2, SHARED, SPEC_B, SHARED, P1][:len(b.leaves)]


def test_his_file_takes_the_place_of_the_first_of_its_items_documents_and_the_others_give_way():
    was = where(placed())
    b = placed({'item': f'S-09@{A}', 'pdf': '/made-up/supplied/spec-a.pdf', 'substance': A, 'replace': [SPEC_A, SPEC_A2, SHARED]})
    assert b.left_out == {SPEC_A: ectd.SWAPPED, SPEC_A2: ectd.SWAPPED}      # the shared one is still B's: not left out
    mine = [l for l in b.leaves if l['source'] == '/made-up/supplied/spec-a.pdf']
    assert len(mine) == 1 and mine[0]['doc'] is None and mine[0]['pages'] == [] and 'supplied by the owner' in mine[0]['note']
    first = next(x for x in was if x[3] == SPEC_A)
    assert (mine[0]['code'], mine[0]['folder'], mine[0]['file']) == first[:3]                       # where the received one was
    assert mine[0]['attrs'] == {'3.2.S': {'substance': 'alphamin', 'manufacturer': 'maker a'}} and mine[0]['title'] == 'Specification'
    now = where(b)
    assert [x for x in now if x[3] in (SPEC_A2, SPEC_A)] == []
    assert [x[3] for x in now].count(SHARED) == 1 and next(x for x in now if x[3] == SHARED)[1].startswith('m3/32-body-data/32s-drug-sub/betadol-ex/')
    assert [x for x in now if x[3] in (CO, NOM_A, SPEC_B, P1)] == [x for x in was if x[3] in (CO, NOM_A, SPEC_B, P1)]
    assert b.swap_at == {f'S-09@{A}'} and b.built_out == []


def test_a_shared_document_his_file_replaces_gives_way_under_its_substance_only():
    was = where(placed())
    b = placed({'item': f'S-09@{B}', 'pdf': '/made-up/supplied/annex-b.pdf', 'substance': B, 'replace': [SHARED]})
    assert b.left_out == {}
    mine = [l for l in b.leaves if l['source'] == '/made-up/supplied/annex-b.pdf']
    assert len(mine) == 1 and mine[0]['folder'].startswith('m3/32-body-data/32s-drug-sub/betadol-ex/')
    assert mine[0]['attrs'] == {'3.2.S': {'substance': 'betadol', 'manufacturer': 'maker b'}}
    now = where(b)
    assert [x for x in now if x[3] == SHARED] == [x for x in was if x[3] == SHARED][:2]               # A's, where they were
    assert [x for x in now if x[3] != SHARED and x[3] != 'annex-b.pdf'] == [x for x in was if x[3] != SHARED]


def test_his_file_takes_the_place_of_a_received_document_that_only_said_not_applicable():
    """What he replaces most: a document that only says «not applicable» (left out of the sequence for that) — his file is the
    item's document now, at its place."""
    was = where(placed())
    b = placed({'item': f'S-01@{A}', 'node': '3.2.S.1.1', 'title': 'Nomenclature', 'pdf': '/made-up/supplied/nom-a.pdf', 'substance': A,
                'replace': [NOM_A]}, said={NOM_A: '«Not applicable» only'})
    assert b.left_out == {NOM_A: ectd.SWAPPED} and b.built_out == []
    mine = [l for l in b.leaves if l['source'] == '/made-up/supplied/nom-a.pdf']
    assert len(mine) == 1 and (mine[0]['code'], mine[0]['folder'], mine[0]['file']) == next(x for x in was if x[3] == NOM_A)[:3]
    assert placed(said={NOM_A: '«Not applicable» only'}).left_out == {NOM_A: '«Not applicable» only'}      # without his file: out


def test_a_file_of_his_whose_documents_are_not_in_the_dossier_goes_by_its_node_at_a_place_of_its_own():
    """The documents it was to replace are no longer read (or a table of contents, which the sequence never holds): his file goes
    as a missing item's does, by its node — beside a received document of the same name, under a name of its own."""
    toc = 'Module 3/3.1 Table of contents of Module 3.pdf'
    b = placed({'item': 'P-01', 'node': '3.2.P.1', 'title': 'Description and composition', 'pdf': '/made-up/supplied/p1.pdf',
                'replace': ['Module 3/3.2.P Examplin/3.2.P.1 Gone.pdf', toc]}, said={}, docs=DOCS + [(toc, '3.1', '3.1 Table of contents')])
    assert b.left_out == {toc: 'table of contents: the eCTD XML replaces it'} and b.swap_at == set()
    assert [l['doc'] for l in b.leaves].count(P1) == 1                                              # the received one stays
    mine = [l for l in b.leaves if l['source'] == '/made-up/supplied/p1.pdf']
    at = next(l for l in b.leaves if l['doc'] == P1)
    assert len(mine) == 1 and mine[0]['folder'] == at['folder'] and mine[0]['file'] == at['file'][:-4] + '-2.pdf'


def test_two_received_documents_of_one_heading_never_share_a_file():
    """An eCTD leaf is one file: two documents of the same number under one substance (a specification and its annex, both
    3.2.S.4.1) each needs its own name — otherwise the second's file overwrites the first's when the sequence is written. The
    same document placed again (a shared document under its pinned folder) keeps its name."""
    b = placed()
    at = {}
    for l in b.leaves:                                            # no two DIFFERENT documents land on one (folder, file)
        prev = at.setdefault((l['folder'], l['file']), l['source'])
        assert prev == l['source'], f"{l['folder']}/{l['file']} is taken by {prev} and {l['source']}"
    spec_a = next(l for l in b.leaves if l['source'].endswith(SPEC_A))      # the specification
    spec_a2 = next(l for l in b.leaves if l['source'].endswith(SPEC_A2))    # its annex, same heading
    assert spec_a['folder'] == spec_a2['folder']                           # one folder…
    assert (spec_a['file'], spec_a2['file']) == ('specification.pdf', 'specification-2.pdf')   # …two names
    spec_b = next(l for l in b.leaves if l['source'].endswith(SPEC_B))      # the other substance keeps the plain name
    assert spec_b['file'] == 'specification.pdf' and spec_b['folder'] != spec_a['folder']
