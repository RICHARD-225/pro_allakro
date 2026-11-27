import { useEffect, useMemo, useState } from 'react';
import {
  ClipboardList, Download, FileSpreadsheet, Wallet, Scale, Receipt, ShoppingBag, HardHat, Trees, Package, ArrowLeftRight,
  History, LayoutDashboard, HandCoins,
} from 'lucide-react';
import { Button, Select } from '@/components/ui';
import CarteDocument from '@/components/rapports/CarteDocument';
import { rapportMoisService, rapportsService } from '@/services';
import { useToast } from '@/contexts/ToastContext';
import { showServerErrors } from '@/utils/errors';
import { formatPeriode } from '@/utils/format';

const FEUILLES = [
  { nom: 'Synthèse', description: 'Indicateurs clés, graphiques et sommaire', icon: LayoutDashboard },
  { nom: 'Rapport du mois', description: 'Rubriques, désignations, coûts unitaires, nombres, coûts totaux et cumul', icon: ClipboardList },
  { nom: 'État par campement', description: 'Travaux du mois par bloc et activité, puis dû, payé et reste', icon: Wallet },
  { nom: 'Tableau par bloc', description: 'Une ligne par bloc, une colonne par activité (montant du mois)', icon: Wallet },
  { nom: 'Paiements campements', description: 'Paiements versés aux responsables (mode, référence)', icon: HandCoins },
  { nom: 'Bilan financier', description: 'Dépenses par catégorie et par campement, total des charges', icon: Scale },
  { nom: 'Dépenses', description: 'Toutes les dépenses, travaux et achats compris', icon: Receipt },
  { nom: 'Achats particuliers', description: 'Achats aux particuliers et règlement des vendeurs', icon: ShoppingBag },
  { nom: 'Travaux', description: "Saisies d'activité : bloc, quantité, unité, prix, montant", icon: HardHat },
  { nom: 'Exploitation', description: 'Chaque bloc : superficie, plantes et travaux', icon: Trees },
  { nom: 'Stock', description: 'État du stock par campement, valeur et alertes', icon: Package },
  { nom: 'Mouvements de stock', description: 'Entrées, sorties et ajustements', icon: ArrowLeftRight },
  { nom: 'Journal', description: 'Historique des actions enregistrées', icon: History },
];

/** Classeur Excel complet (fin de mois, pour le patron) : toutes les feuilles du mois, ou d'un seul campement. */
export default function ClasseurExcel({ campements, cible = false }) {
  const toast = useToast();
  const [periodes, setPeriodes] = useState([]);
  const [periode, setPeriode] = useState('');
  const [campementId, setCampementId] = useState('');
  const [enCours, setEnCours] = useState(false);
  useEffect(() => {
    rapportMoisService.get()
      .then((r) => { setPeriodes(r.periodes); setPeriode(r.periode); })
      .catch((err) => showServerErrors(err, { toast }));
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const libelle = useMemo(() => campements.find((c) => String(c.id) === String(campementId))?.nom || "Toute l'exploitation",
    [campementId, campements]);

  const telecharger = async () => {
    setEnCours(true);
    try {
      const fichier = await rapportsService.telecharger({ periode, campement_id: campementId || undefined });
      toast.success(`Classeur téléchargé : ${fichier}`);
    } catch (err) {
      showServerErrors(err, { toast });
    } finally {
      setEnCours(false);
    }
  };

  return (
    <CarteDocument
      id="excel" icone={FileSpreadsheet} titre="Classeur Excel complet" pour="Pour le patron" moment="À la fin du mois" cible={cible}
      resume={`${periode ? formatPeriode(periode) : 'Toutes les périodes'} · ${libelle} · ${FEUILLES.length} feuilles`}
      action={<Button onClick={telecharger} loading={enCours}>{!enCours && <Download size={16} />} Télécharger le classeur</Button>}
    >
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <Select label="Période" value={periode} onChange={(e) => setPeriode(e.target.value)}
          options={periodes.map((p) => ({ value: p, label: formatPeriode(p) }))} placeholder="Toutes les périodes" />
        <Select label="Campement" value={campementId} onChange={(e) => setCampementId(e.target.value)}
          options={campements.map((c) => ({ value: String(c.id), label: c.nom }))} placeholder="Toute l'exploitation" emptyLabel="Toute l'exploitation" />
      </div>
      <details className="group rounded-xl border border-ink-100 px-4 py-3">
        <summary className="cursor-pointer select-none text-sm font-medium text-ink-700">Voir les {FEUILLES.length} feuilles du classeur</summary>
        <ul className="mt-3 grid grid-cols-1 gap-x-6 gap-y-2.5 sm:grid-cols-2">
          {FEUILLES.map((f, i) => {
            const Icone = f.icon;
            return (
              <li key={f.nom} className="flex items-start gap-2.5">
                <Icone size={16} className="mt-0.5 shrink-0 text-forest-600" />
                <span className="min-w-0 text-sm text-ink-800">
                  <span className="mr-1.5 text-xs tabular-nums text-ink-400">{i + 1}.</span>{f.nom}
                  <span className="block text-xs text-ink-500">{f.description}</span>
                </span>
              </li>
            );
          })}
        </ul>
      </details>
    </CarteDocument>
  );
}
