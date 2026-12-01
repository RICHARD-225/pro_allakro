import { useState } from 'react';
import { ClipboardPen, Eye, Printer } from 'lucide-react';
import { Button, Select } from '@/components/ui';
import CarteDocument from '@/components/rapports/CarteDocument';
import { useApercuPdf } from '@/components/rapports/ApercuPdf';
import { paiementsCampementService } from '@/services';
import { useToast } from '@/contexts/ToastContext';
import { showServerErrors } from '@/utils/errors';

export const TOUS = 'tous';

/**
 * Fiche des travaux (début de mois, pour les responsables de campement) : fiche VIERGE à remplir à la main. On choisit un
 * campement (son nom est imprimé), « Tous les campements » (un seul PDF, une fiche par campement) ou aucun (fiche vierge).
 */
export default function FicheTravaux({ campements, campementInitial = '', cible = false }) {
  const toast = useToast();
  const [campementId, setCampementId] = useState(campementInitial);
  const [enCours, setEnCours] = useState(false);
  const { voir, dialogue } = useApercuPdf();
  const actifs = campements.filter((c) => c.actif !== false);
  const tous = campementId === TOUS;
  const campement = campements.find((c) => String(c.id) === String(campementId));

  const params = tous ? { tous: 1 } : { campement_id: campementId || undefined };
  const telecharger = async () => {
    setEnCours(true);
    try {
      const fichier = await paiementsCampementService.telechargerFicheTravaux(params);
      toast.success(`${tous ? 'Fiches téléchargées' : 'Fiche téléchargée'} : ${fichier}`);
    } catch (err) {
      showServerErrors(err, { toast });
    } finally {
      setEnCours(false);
    }
  };

  return (
    <CarteDocument
      id="fiche" icone={ClipboardPen} titre="Fiche des travaux à remplir" pour="Pour les responsables" moment="Au début du mois" cible={cible}
      resume={tous ? `${actifs.length} fiche${actifs.length > 1 ? 's' : ''}, une page par campement` : (campement ? campement.nom : 'Fiche vierge : le campement se note à la main')}
      action={(
        <>
          <Button variant="outline" onClick={() => voir('Fiche des travaux', () => paiementsCampementService.voirFicheTravaux(params))} disabled={tous && !actifs.length}>
            <Eye size={16} /> Aperçu
          </Button>
          <Button onClick={telecharger} loading={enCours} disabled={tous && !actifs.length}>
          {!enCours && <Printer size={16} />} {tous ? 'Imprimer les fiches de tous les campements (PDF)' : 'Imprimer la fiche (PDF)'}
          </Button>
        </>
      )}
    >
      <Select label="Campement" value={campementId} onChange={(e) => setCampementId(e.target.value)}
        options={[{ value: TOUS, label: 'Tous les campements (un seul PDF)' }, ...campements.map((c) => ({ value: String(c.id), label: c.nom }))]}
        placeholder="Fiche vierge" emptyLabel="Fiche vierge" />
      {dialogue}
    </CarteDocument>
  );
}
