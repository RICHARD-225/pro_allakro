import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ClipboardList, Eye, EyeOff, Printer } from 'lucide-react';
import { Button, Card, ErrorState, Input, Select } from '@/components/ui';
import CarteDocument from '@/components/rapports/CarteDocument';
import ApercuRapportMois from '@/components/rapports/ApercuRapportMois';
import { rapportMoisService } from '@/services';
import { useAuth } from '@/contexts/AuthContext';
import { useToast } from '@/contexts/ToastContext';
import { useReglagesRapports } from '@/hooks/useReglagesRapports';
import { showServerErrors, today } from '@/utils/errors';
import { formatPeriode } from '@/utils/format';

/**
 * Rapport du mois (fin de mois, pour le patron) : on choisit le mois et, au besoin, un campement, puis on imprime. Le
 * « Fait à » et le signataire viennent des Paramètres ; l'aperçu à l'écran est replié tant qu'on ne le demande pas.
 */
export default function RapportDuMois({ campements, cible = false }) {
  const toast = useToast();
  const { user } = useAuth();
  const { lieu, signataire } = useReglagesRapports();
  const [periode, setPeriode] = useState('');
  const [campementId, setCampementId] = useState('');
  const [dateSignature, setDateSignature] = useState(today());
  const [donnees, setDonnees] = useState(null);
  const [erreur, setErreur] = useState(false);
  const [enCours, setEnCours] = useState(false);
  const [apercu, setApercu] = useState(false);

  useEffect(() => {
    let annule = false;
    rapportMoisService.get({ periode: periode || undefined, campement_id: campementId || undefined })
      .then((r) => { if (!annule) { setDonnees(r); setErreur(false); } })
      .catch(() => { if (!annule) setErreur(true); });
    return () => { annule = true; };
  }, [periode, campementId]);

  const imprimer = async () => {
    setEnCours(true);
    try {
      const fichier = await rapportMoisService.telechargerPdf({
        periode: donnees.periode, campement_id: campementId || undefined, date_signature: dateSignature || undefined,
      });
      toast.success(`Rapport téléchargé : ${fichier}`);
    } catch (err) {
      showServerErrors(err, { toast });
    } finally {
      setEnCours(false);
    }
  };

  if (erreur) return <ErrorState onRetry={() => setPeriode((p) => `${p}`)} />;
  const mois = donnees ? Array.from(new Set([donnees.periode, ...donnees.periodes])).sort().reverse() : [];
  const signe = signataire || user?.name || '';

  return (
    <div className="space-y-4" data-testid="rapport-mois">
      <CarteDocument
        id="rapport" icone={ClipboardList} titre="Rapport du mois" pour="Pour le patron" moment="À la fin du mois" cible={cible}
        resume={(
          <>
            Fait à <span className="font-medium text-ink-700">{lieu || 'non renseigné'}</span>, signé <span className="font-medium text-ink-700">{signe || '—'}</span>
            {' · '}<Link to="/parametres#rapports" className="text-forest-700 hover:underline">Modifier</Link>
          </>
        )}
        action={(
          <>
            <Button variant="outline" onClick={() => setApercu((a) => !a)} disabled={!donnees} aria-expanded={apercu}>
              {apercu ? <EyeOff size={16} /> : <Eye size={16} />} {apercu ? "Masquer l'aperçu" : "Afficher l'aperçu"}
            </Button>
            <Button onClick={imprimer} loading={enCours} disabled={!donnees}>{!enCours && <Printer size={16} />} Imprimer (PDF)</Button>
          </>
        )}
      >
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <Select label="Mois" value={donnees?.periode || ''} onChange={(e) => setPeriode(e.target.value)} disabled={!donnees}
            options={mois.map((p) => ({ value: p, label: formatPeriode(p) }))} />
          <Select label="Campement" value={campementId} onChange={(e) => setCampementId(e.target.value)}
            options={campements.map((c) => ({ value: String(c.id), label: c.nom }))} placeholder="Toute l'exploitation" emptyLabel="Toute l'exploitation" />
          <Input label="Le" type="date" value={dateSignature} onChange={(e) => setDateSignature(e.target.value)} />
        </div>
      </CarteDocument>

      {apercu && donnees && (
        <div className="animate-fade-in">
          <ApercuRapportMois donnees={donnees} lieu={donnees.lieu} signataire={donnees.signataire || signe} dateSignature={dateSignature} />
        </div>
      )}
      {apercu && !donnees && <Card className="p-6 text-sm text-ink-500">Préparation du rapport…</Card>}
    </div>
  );
}
