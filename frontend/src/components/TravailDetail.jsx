import { useState } from 'react';
import { Ban, RotateCcw, Pencil } from 'lucide-react';
import { Badge, Button, Modal } from '@/components/ui';
import RowActions from '@/components/RowActions';
import { useToast } from '@/contexts/ToastContext';
import { travauxService } from '@/services';
import { formatDate, formatFCFA, formatPrix, formatQuantite } from '@/utils/format';
import { showServerErrors } from '@/utils/errors';
import { STATUT_TRAVAIL_LABELS } from '@/constants';

function Ligne({ label, children }) {
  return (
    <div className="flex justify-between gap-3 border-b border-ink-100 py-1.5 text-sm last:border-0">
      <span className="text-ink-500">{label}</span>
      <span className="text-right font-medium tabular-nums text-ink-800">{children ?? '—'}</span>
    </div>
  );
}

/**
 * Fiche d'une saisie d'activité (refonte client) : bloc, activité, date, quantité × prix = montant, statut.
 * Une saisie est payée en totalité à l'enregistrement : aucun paiement à faire depuis cette fiche (30 nov. 2026).
 * Pied : « Modifier » ; annuler / supprimer dans « ⋯ ».
 */
export default function TravailDetail({ travail, onClose, onChange, onAnnuler, onModifier, onSupprimer }) {
  const toast = useToast();
  const [enCours, setEnCours] = useState(false);

  if (!travail) return null;
  const annule = travail.statut === 'ANNULE';
  const peutAnnuler = !annule && onAnnuler;

  const retablir = async () => {
    setEnCours(true);
    try {
      onChange?.(await travauxService.retablir(travail.id));
      toast.success('Saisie rétablie');
    } catch (err) {
      showServerErrors(err, { toast });
    } finally {
      setEnCours(false);
    }
  };

  return (
    <Modal open={!!travail} onClose={onClose} title={`${travail.activite} — ${travail.bloc_nom}`} size="lg"
      footer={
        <>
          {(peutAnnuler || onSupprimer) && (
            <div className="mr-auto">
              <RowActions
                menu={[peutAnnuler && { label: 'Annuler la saisie', icon: Ban, onClick: () => onAnnuler(travail) }]}
                onDelete={onSupprimer ? () => onSupprimer(travail) : undefined}
                menuButtonClassName="rounded-lg border border-ink-200 bg-white p-2.5 text-ink-600 transition-colors hover:bg-cream-50 hover:text-ink-800"
              />
            </div>
          )}
          {annule && (
            <Button variant="outline" onClick={retablir} loading={enCours}><RotateCcw size={15} /> Rétablir</Button>
          )}
          {!annule && onModifier && (
            <Button variant="outline" onClick={() => onModifier(travail)}><Pencil size={15} /> Modifier</Button>
          )}
          <Button onClick={onClose}>Fermer</Button>
        </>
      }>
      <div className="space-y-4">
        <div className="flex flex-wrap items-center gap-2">
          <Badge status={travail.statut}>{STATUT_TRAVAIL_LABELS[travail.statut]}</Badge>
          {travail.precision_requise && <Badge status="planned">Activité « AUTRE »</Badge>}
          <span className="text-sm text-ink-500">{travail.plantation_nom} · {travail.campement_nom} · {travail.bloc_nom}</span>
        </div>
        <section>
          <Ligne label="Activité">{travail.activite}</Ligne>
          <Ligne label="Date">{formatDate(travail.date_travail)}</Ligne>
          <Ligne label="Quantité">{formatQuantite(travail.quantite, travail.unite)}</Ligne>
          <Ligne label="Prix unitaire">{formatPrix(travail.prix_unitaire, travail.unite)}</Ligne>
          <Ligne label="Montant">{formatFCFA(travail.montant_total)}</Ligne>
          {travail.observation && <Ligne label="Observation">{travail.observation}</Ligne>}
        </section>
        <p className="text-xs text-ink-500">
          {annule ? "Saisie annulée : elle ne compte plus dans le dû du campement. « Rétablir » la remet en vigueur."
            : travail.paiement_statut && travail.paiement_statut !== 'PAYEE'
              ? 'Le montant compte dans le dû du campement ; le reste à payer se voit dans le compte du campement.'
              : "Saisie payée à l'enregistrement : le montant est compté dans les dépenses et dans le compte du campement."}
        </p>
      </div>
    </Modal>
  );
}
