import { useEffect, useMemo, useState } from 'react';
import {
  ClipboardList, Download, Eye, FileSpreadsheet, Scale, Receipt, ShoppingBag, HardHat, Package, LayoutDashboard, Tent, Grid2x2,
} from 'lucide-react';
import { Button, Select } from '@/components/ui';
import CarteDocument from '@/components/rapports/CarteDocument';
import ApercuClasseur from '@/components/rapports/ApercuClasseur';
import { rapportMoisService, rapportsService } from '@/services';
import { useToast } from '@/contexts/ToastContext';
import { showServerErrors } from '@/utils/errors';
import { formatPeriode } from '@/utils/format';

// Neuf feuilles (plus de Journal depuis le 1er déc. 2026), classées du plus lu au plus détaillé ; chaque feuille est une grande base à filtrer
const FEUILLES = [
  { nom: 'Synthèse', description: 'Les chiffres clés, des graphiques et le sommaire', icon: LayoutDashboard },
  { nom: 'Rapport du mois', description: 'Le rapport imprimé, en cellules fusionnées et colorées par rubrique', icon: ClipboardList },
  { nom: 'Bilan financier', description: 'Dépenses par rubrique, catégorie et campement, total des charges', icon: Scale },
  { nom: 'Campements', description: 'Dû, payé et reste de chaque campement, puis les paiements versés', icon: Tent },
  { nom: 'Blocs', description: 'Tous les blocs ensemble : superficie, plants et travaux du mois par activité', icon: Grid2x2 },
  { nom: 'Travaux', description: "Chaque saisie d'activité : bloc, quantité, prix, montant", icon: HardHat },
  { nom: 'Dépenses', description: 'Toutes les dépenses, une ligne chacune', icon: Receipt },
  { nom: 'Achats particuliers', description: 'Achats aux particuliers et règlement des vendeurs', icon: ShoppingBag },
  { nom: 'Stock', description: 'État du stock de chaque campement et ses mouvements', icon: Package },
];

/** Classeur Excel complet (fin de mois, pour le patron) : toutes les feuilles du mois, ou d'un seul campement. */
export default function ClasseurExcel({ campements, cible = false }) {
  const toast = useToast();
  const [periodes, setPeriodes] = useState([]);
  const [periode, setPeriode] = useState('');
  const [campementId, setCampementId] = useState('');
  const [enCours, setEnCours] = useState(false);
  const [apercu, setApercu] = useState(false);
  useEffect(() => {
    rapportMoisService.get()
      .then((r) => { setPeriodes(r.periodes); setPeriode(r.periode); })
      .catch((err) => showServerErrors(err, { toast }));
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const libelle = useMemo(() => campements.find((c) => String(c.id) === String(campementId))?.nom || "Toute l'exploitation",
    [campementId, campements]);

  const params = { periode, campement_id: campementId || undefined };
  const telecharger = async () => {
    setEnCours(true);
    try {
      const fichier = await rapportsService.telecharger(params);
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
      action={(
        <>
          <Button variant="outline" onClick={() => setApercu(true)} disabled={!periode}><Eye size={16} /> Aperçu</Button>
          <Button onClick={telecharger} loading={enCours}>{!enCours && <Download size={16} />} Télécharger le classeur</Button>
        </>
      )}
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
      <ApercuClasseur open={apercu} onClose={() => setApercu(false)} params={params} onTelecharger={telecharger} telechargement={enCours} />
    </CarteDocument>
  );
}
