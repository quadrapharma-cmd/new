"""Every requirement has an eCTD 3.2.2 placement that exists in the backbone:
m1 nodes in the EG provisional folder map (leaf containers), M2–M5 nodes as
ICH DTD elements."""
import csv, re
import pytest
from conftest import REPO
from dossier_engine import packs

PROFILE = REPO / 'docs' / 'ctd' / 'ectd' / 'EG-PROVISIONAL-PROFILE-v0'


@pytest.fixture(scope='module')
def pack():
    return packs.load('eda.ctd.nta065.v5')


def m1_leaves():
    out = {}
    for r in csv.DictReader(open(PROFILE / 'folders.csv', encoding='utf-8')):
        if r['ctd_number']:
            out[r['ctd_number']] = r['kind']
    return out


def ich_elements():
    dtd = (PROFILE / 'util' / 'dtd' / 'ich-ectd-3-2.dtd').read_text(encoding='utf-8')
    return re.findall(r'<!ELEMENT\s+(m[2-5][a-z0-9-]*)', dtd)


def ich_has(node, elements):
    stem = 'm' + node.lower().replace('.', '-') + '-'
    return any(e.startswith(stem) and not e[len(stem)].isdigit() for e in elements)


def test_every_requirement_placed(pack):
    m1, els = m1_leaves(), ich_elements()
    for r in pack.requirements:
        nodes = r['ectd']['nodes']
        if r['id'] == 'M5-01':
            assert nodes == []          # TOC: CTD output only
            continue
        assert nodes, r['id']
        for n in nodes:
            if n.startswith('1.'):
                assert m1.get(n) in ('leaf container', 'pi-doc container'), (r['id'], n, m1.get(n))
            else:
                assert ich_has(n, els), (r['id'], n)


def test_placement_module_consistent(pack):
    for r in pack.requirements:
        for n in r['ectd']['nodes']:
            m = int(n.split('.')[0])
            assert m == r['module'] or (r['id'] in ('M1-39', 'M1-40') and n == '3.2.R'), (r['id'], n)


def test_assumptions_are_tagged(pack):
    for r in pack.requirements:
        if 'ASSUMPTION' in r['ectd']['source']:
            assert r['ectd']['provenance'] == 'ASSUMPTION', r['id']


def test_the_ctd_copy_puts_each_makers_documents_in_its_own_item(pack):
    """A substance made by two makers is two items of each 3.2.S heading in ctd.zip, one for each maker. The sequence names the
    substance and the maker on each of its documents, but ctd.zip found the item by the substance's name alone: the later maker's
    item took both makers' documents and the first maker's stayed empty (a real dossier, 6/12). Now each goes to its own maker's;
    a substance of one maker is still found by its name alone, whatever maker its documents carry. Made-up names (rule 7)."""
    from dossier_engine.combined import ctdzip
    from dossier_engine.resolver import resolve
    from dossier_engine.writers.ectd32 import Doc
    E = {'manufacturer': 'Example Pharma Ltd., Example City',
         'substances': {'Zentorine (Alpha)': {'substance': 'zentorine', 'manufacturer': 'Alpha Actives Ltd., Alpha Town'},
                        'Zentorine (Beta)': {'substance': 'zentorine', 'manufacturer': 'Beta Chemicals Co., Beta Town'},
                        'Calvorate (Gamma)': {'substance': 'calvorate', 'manufacturer': 'Gamma Synthesis Ltd., Gamma Town'}}}
    slots = resolve(ctdzip.profile_of({}, E), pack, validate=False)
    by = {s.slot_id: s for s in slots}
    docs = []
    for node in ('3.2.S.2.1', '3.2.S.4.1', '3.2.S.7.1'):
        for who, sub, mk in (('alpha', 'zentorine', 'alpha actives ltd., alpha town'), ('beta', 'zentorine', 'beta chemicals co., beta town'),
                             ('gamma', 'calvorate', 'example pharma ltd., example city')):    # the last: its documents carry another maker
            docs.append(Doc(node=node, file=f'/seq/{who}-{node}.pdf', title=f'{node} {who}', substance=sub, manufacturer=mk))
    files, unplaced = ctdzip.place(slots, docs, E)
    assert unplaced == []
    went = {f['file']: by[sid] for sid, fs in files.items() for f in fs}
    own = {'alpha': 'Zentorine (Alpha)', 'beta': 'Zentorine (Beta)', 'gamma': 'Calvorate (Gamma)'}
    for d in docs:
        who = d.file.split('/')[-1].split('-')[0]
        assert went[d.file].item and went[d.file].item['name'] == own[who], (d.file, went[d.file].slot_id)
    for node in ('3.2.S.2.1', '3.2.S.4.1'):                     # each maker's item of a heading holds its own document, one each
        held = sorted(went[d.file].slot_id for d in docs if d.node == node)
        assert len(set(held)) == 3, held


def test_the_ctd_copy_puts_a_module_1_document_in_its_makers_item(pack):
    """Module 1 has an item for each maker too (a certificate of analysis from each), and the sequence names no substance on a
    Module 1 document: none was placed, and every maker's item read as missing (a real dossier, 13/12). One written or supplied
    for an item goes to that item (`Doc.slot`, which the eCTD stage records); a received one goes to a maker's item only where
    the heading has no other item; with several makers nothing says whose it is, and it stays unplaced — never guessed.
    Made-up names (rule 7)."""
    from dossier_engine.combined import ctdzip
    from dossier_engine.resolver import resolve
    from dossier_engine.writers.ectd32 import Doc

    def slots_of(E):
        slots = resolve(ctdzip.profile_of({}, E), pack, validate=False)
        return slots, {s.slot_id: s for s in slots}

    one = {'manufacturer': 'Example Pharma Ltd., Example City',
           'substances': {'Zentorine (Alpha)': {'substance': 'zentorine', 'manufacturer': 'Alpha Actives Ltd., Alpha Town'}}}
    two = {'manufacturer': one['manufacturer'],
           'substances': {**one['substances'], 'Zentorine (Beta)': {'substance': 'zentorine', 'manufacturer': 'Beta Chemicals Co., Beta Town'}}}
    # two makers: each supplied certificate to its own item; a received one names nobody
    slots, by = slots_of(two)
    coa = {s.item['name']: s.slot_id for s in slots if s.slot_id.startswith('M1-35@')}
    assert set(coa) == {'Zentorine (Alpha)', 'Zentorine (Beta)'}
    docs = [Doc(node='1.2.9', file='/seq/alpha.pdf', title='Certificate of analysis - Zentorine (Alpha)', slot=coa['Zentorine (Alpha)']),
            Doc(node='1.2.9', file='/seq/beta.pdf', title='Certificate of analysis - Zentorine (Beta)', slot=coa['Zentorine (Beta)']),
            Doc(node='1.2.9', file='/seq/received.pdf', title='Certificate of analysis')]
    files, unplaced = ctdzip.place(slots, docs, two)
    assert [f['file'] for f in files[coa['Zentorine (Alpha)']]] == ['/seq/alpha.pdf']
    assert [f['file'] for f in files[coa['Zentorine (Beta)']]] == ['/seq/beta.pdf']
    assert [u['file'] for u in unplaced] == ['received.pdf']
    # one maker: the received certificate can only be its own; the heading of the GMP certificates has the product
    # manufacturer's item beside the maker's, and a document that names nobody stays the product manufacturer's
    slots, by = slots_of(one)
    own = next(s.slot_id for s in slots if s.slot_id.startswith('M1-35@'))
    docs = [Doc(node='1.2.9', file='/seq/received.pdf', title='Certificate of analysis'),
            Doc(node='1.2.2.3', file='/seq/gmp.pdf', title='GMP certificate')]
    files, unplaced = ctdzip.place(slots, docs, one)
    assert unplaced == [] and [f['file'] for f in files[own]] == ['/seq/received.pdf']
    took = next(sid for sid, fs in files.items() if fs[0]['file'] == '/seq/gmp.pdf')
    assert by[took].item is None, took
