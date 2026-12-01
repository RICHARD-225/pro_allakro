import { useEffect, useState } from 'react';
import { Eye, FileDown, ScrollText } from 'lucide-react';
import { Button, Select } from '@/components/ui';
import CarteDocument from '@/components/rapports/CarteDocument';
import { useApercuPdf } from '@/components/rapports/ApercuPdf';
import { TOUS } from '@/components/rapports/FicheTravaux';
import { paiementsCampementService, rapportMoisService } from '@/services';
import { useToast } from '@/contexts/ToastContext';
import { showServerErrors } from '@/utils/errors';
import { formatPeriode } from '@/utils/format';

/**
 * Relevé de situation (fin de mois, pour les responsables de campement) : travaux, paiements et reste à payer. Pour un
 * campement : de son premier mois au mois en cours, ou la période choisie. « Tous les campements » : un seul PDF, un relevé
 * par campement, sur le mois choisi (le mois en cours par défaut).
 */
export default function Releve({ campements, campementInitial = '', cible = false }) {
  const toast = useToast();
  const [campementId, setCampementId] = useState(campementInitial);
  const [mois, setMois] = useState([]);
  const [debut, setDebut] = useState('');
  const [fin, setFin] = useState('');
  const [enCours, setEnCours] = useState(false);
  const { voir, dialogue } = useApercuPdf();
  const tous = campementId === TOUS;
  const actifs = campements.filter((c) => c.actif !== false);

  useEffect(() => {
    setMois([]); setDebut(''); setFin('');
    if (tous) {
      rapportMoisService.get().then((r) => setMois(r.periodes)).catch(() => setMois([]));
    } else if (campementId) {
      paiementsCampementService.compte(campementId).then((c) => setMois(c.mois.map((m) => m.periode))).catch(() => setMois([]));
    }
  }, [campementId, tous]);

  const options = mois.map((p) => ({ value: p, label: formatPeriode(p) }));
  const invalide = debut && fin && debut > fin;
  const campement = campements.find((c) => String(c.id) === String(campementId));

  const periode = { debut: debut || undefined, fin: fin || undefined };
  const apercu = () => voir('Relevé de situation', () => (tous
    ? paiementsCampementService.voirReleves(periode)
    : paiementsCampementService.voirReleve(campementId, periode)));
  const telecharger = async () => {
    setEnCours(true);
    try {
      const fichier = tous
        ? await paiementsCampementService.telechargerReleves(periode)
        : await paiementsCampementService.telechargerReleve(campementId, periode);
      toast.success(`${tous ? 'Relevés téléchargés' : 'Relevé téléchargé'} : ${fichier}`);
    } catch (err) {
      showServerErrors(err, { toast });
    } finally {
      setEnCours(false);
    }
  };

  let resume = 'Aucun campement choisi';
  if (tous) resume = `${actifs.length} relevé${actifs.length > 1 ? 's' : ''}, au moins une page par campement`;
  else if (campement) resume = `${campement.nom}${campement.responsable_nom ? ` · ${campement.responsable_nom}` : ''}`;

  return (
    <CarteDocument
      id="releve" icone={ScrollText} titre="Relevé de situation" pour="Pour les responsables" moment="À la fin du mois" cible={cible}
      resume={resume}
      action={(
        <>
          <Button variant="outline" onClick={apercu} disabled={!campementId || !!invalide || (tous && !actifs.length)}>
            <Eye size={16} /> Aperçu
          </Button>
          <Button onClick={telecharger} loading={enCours} disabled={!campementId || !!invalide || (tous && !actifs.length)}>
            {!enCours && <FileDown size={16} />} {tous ? 'Télécharger les relevés de tous les campements (PDF)' : 'Télécharger le relevé (PDF)'}
          </Button>
        </>
      )}
    >
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <Select label="Campement" required value={campementId} onChange={(e) => setCampementId(e.target.value)}
          options={[{ value: TOUS, label: 'Tous les campements (un seul PDF)' }, ...campements.map((c) => ({ value: String(c.id), label: c.nom }))]}
          placeholder="Choisir un campement…" />
        <Select label="Du mois" value={debut} onChange={(e) => setDebut(e.target.value)} options={[...options].reverse()}
          placeholder={tous ? 'Mois en cours' : 'Premier mois'} disabled={!campementId} />
        <Select label="Au mois" value={fin} onChange={(e) => setFin(e.target.value)} options={options}
          placeholder="Mois en cours" disabled={!campementId} error={invalide ? 'Avant le mois de début' : undefined} />
      </div>
      {dialogue}
    </CarteDocument>
  );
}
