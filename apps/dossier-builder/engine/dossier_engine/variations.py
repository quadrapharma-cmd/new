"""Variation picker (P3 start): search the EDA variation list and plan a submission.
Classification and wording come from the pack (EDA Variation Self-Guided Tool snapshot,
GL.CAPP.026 v6); the only computation is the grouping rule (highest class) and the
eCTD submission type/mode mapping (EG TG draft Annex 6)."""
import re
import yaml
from dossier_engine.yamlfast import load as yload
from .packs import PACKS_DIR

PACK = PACKS_DIR / 'eda.variations.gl026.v6'


class Variations:
    def __init__(self, root=PACK):
        self.meta = yload(open(root / 'pack.yaml', encoding='utf-8'))
        self.items = yload(open(root / 'variations.yaml', encoding='utf-8'))
        self.by_id = {v['id']: v for v in self.items}
        self.order = self.meta['class_order']

    def search(self, q='', group=None, pac=None):
        words = [w for w in re.findall(r'\w+', (q or '').lower()) if len(w) > 1]
        out = []
        for v in self.items:
            if group and v['group'] != group or pac and v['pac'] != pac:
                continue
            hay = f"{v['request']} {v['type']} {v['group']}".lower()
            if all(w in hay for w in words):
                out.append(v)
        return out

    def family(self, product_class=None, dossier_kind=None):
        """The EG eCTD submission-type family (Annex 6) for a product: an innovator dossier → innovative;
        a biological or vaccine → biological; everything else → pharmaceutical. `product_class` is the
        sheet string (human/biological/vaccine) or the eCTD env's product_class.class."""
        fam = self.meta.get('submission_family') or {}
        if dossier_kind == 'innovator':
            return fam.get('innovator', 'innovative')
        pc = product_class.get('class') if isinstance(product_class, dict) else product_class
        return (fam.get('by_product_class') or {}).get(pc) or fam.get('default', 'pharmaceutical')

    def domain_of(self, ids):
        """A group of variations is a quality (CMC) submission once any change is a quality change; it is an
        administrative submission only when every change in it is administrative (GL.CAPP.026 v6 type)."""
        kinds = [self.by_id[i].get('type') for i in ids if i in self.by_id]
        return 'administrative' if kinds and all(t == 'Administrative' for t in kinds) else 'quality'

    def submission_type(self, pac, product_class=None, dossier_kind=None, domain='quality'):
        """The Annex 6 code for a change of class `pac` in a product's family. Pharmaceutical codes carry the
        magnitude for every domain; innovative/biological split quality (by magnitude) from administrative."""
        cv = self.meta['ectd_submission_type']
        node = cv.get(self.family(product_class, dossier_kind)) or cv['pharmaceutical']
        node = node.get(domain, node.get('quality')) if isinstance(node, dict) and ('quality' in node or 'administrative' in node) else node
        return node.get(pac) if isinstance(node, dict) else node

    def plan(self, ids, product_class=None, dossier_kind=None):
        chosen = [self.by_id[i] for i in ids if i in self.by_id]
        unknown = [i for i in ids if i not in self.by_id]
        if not chosen:
            return {'ok': False, 'unknown': unknown}
        top = max((v['pac'] for v in chosen), key=self.order.index)
        domain = self.domain_of([v['id'] for v in chosen])
        return {
            'ok': True, 'unknown': unknown, 'class': top,
            'family': self.family(product_class, dossier_kind), 'domain': domain,
            'submission_type': self.submission_type(top, product_class, dossier_kind, domain),
            'mode': 'single' if len(chosen) == 1 else 'grouping',
            'rule': self.meta['grouping_rule'],
            'items': [{'id': v['id'], 'request': v['request'], 'pac': v['pac'], 'conditions': v['conditions'],
                       'requirements': v['requirements'], 'source': v['source']} for v in chosen],
        }
