"""Format unique des chiffres (19 nov. 2026) : le même partout (messages, reçus, fiches, rapports) et que l'interface."""
from django.test import SimpleTestCase

from apps.core import formats

E = formats.ESPACE  # espace fine insécable (U+202F), comme Intl fr-FR dans l'interface


class FormatsTests(SimpleTestCase):
    def test_nombres_montants_prix_et_quantites(self):
        self.assertEqual(formats.nombre(1000), f'1{E}000')
        self.assertEqual(formats.nombre('12.500'), '12,5')
        self.assertEqual(formats.nombre(23.333), '23,33')
        self.assertEqual(formats.nombre(-1234.5), f'-1{E}234,5')
        self.assertEqual(formats.nombre(None), '0')
        self.assertEqual(formats.fcfa(150000.4), f'150{E}000{E}FCFA')
        self.assertEqual(formats.fcfa(2.5), f'3{E}FCFA')  # arrondi au franc
        self.assertEqual(formats.prix(12.5, 'plantes'), f'12,5{E}FCFA / plant')
        self.assertEqual(formats.quantite(3000, 'kg'), f'3{E}000{E}kg')
        self.assertEqual(formats.quantite(1000, 'plantes'), f'1{E}000{E}plants')
        self.assertEqual(formats.pour_pdf(formats.fcfa(1500)), '1\u00a0500\u00a0FCFA')
