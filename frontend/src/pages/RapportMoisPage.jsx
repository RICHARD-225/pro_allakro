import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { ClipboardList } from 'lucide-react';
import PageHeader from '@/components/PageHeader';
import RapportDuMois from '@/components/rapports/RapportDuMois';
import ClasseurExcel from '@/components/rapports/ClasseurExcel';
import FicheTravaux from '@/components/rapports/FicheTravaux';
import Releve from '@/components/rapports/Releve';
import { campementsService } from '@/services';

const DOCUMENTS = ['rapport', 'excel', 'fiche', 'releve'];

function Section({ id, titre, sousTitre, children }) {
  return (
    <section aria-labelledby={id} className="space-y-3">
      <div>
        <h2 id={id} className="text-base font-semibold text-ink-900">{titre}</h2>
        <p className="text-sm text-ink-500">{sousTitre}</p>
      </div>
      {children}
    </section>
  );
}

/**
 * Documents à imprimer (21 nov. 2026), rangés par destinataire et par moment plutôt que par type de fichier :
 * - fin de mois, pour le patron : rapport du mois (PDF) et classeur Excel ;
 * - pour les responsables de campement : fiche des travaux (début de mois) et relevé de situation (fin de mois).
 * Chaque document est une carte avec ses réglages et un seul bouton d'impression. Une adresse `?onglet=fiche&campement=12`
 * (depuis la fiche d'un campement) amène directement à la bonne carte, campement déjà choisi.
 */
export default function RapportMoisPage() {
  const [params] = useSearchParams();
  const demande = params.get('onglet');
  const cible = DOCUMENTS.includes(demande) ? demande : '';
  const campementDemande = params.get('campement') || '';
  const [campements, setCampements] = useState([]);
  useEffect(() => { campementsService.getAll().then(setCampements).catch(() => setCampements([])); }, []);

  // Arrivée depuis un lien direct : la carte demandée est amenée à l'écran
  useEffect(() => {
    if (!cible) return undefined;
    const attente = setTimeout(() => document.getElementById(`doc-${cible}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 250);
    return () => clearTimeout(attente);
  }, [cible]);

  return (
    <div className="space-y-6 sm:space-y-8">
      <PageHeader title="Documents à imprimer" subtitle="Rapport de fin de mois, classeur Excel, fiches et relevés des campements" icon={ClipboardList} />

      <Section id="docs-patron" titre="Fin de mois · pour le patron" sousTitre="Le bilan du mois : rapport imprimable et classeur Excel complet.">
        <RapportDuMois campements={campements} cible={cible === 'rapport'} />
        <ClasseurExcel campements={campements} cible={cible === 'excel'} />
      </Section>

      <Section id="docs-responsables" titre="Pour les responsables de campement" sousTitre="La fiche à remettre en début de mois et le relevé de fin de mois, pour un campement ou pour tous d'un coup.">
        <div className="space-y-4">
          <FicheTravaux campements={campements} campementInitial={cible === 'fiche' ? campementDemande : ''} cible={cible === 'fiche'} />
          <Releve campements={campements} campementInitial={cible === 'releve' ? campementDemande : ''} cible={cible === 'releve'} />
        </div>
      </Section>
    </div>
  );
}
