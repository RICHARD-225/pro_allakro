import { useState, useEffect, useCallback, useMemo } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import {
  ArrowLeft, TreePine, Leaf, Info as InfoIcon, Plus, Pencil, Wallet, HardHat, Receipt, Hourglass,
  CheckCircle2, ClipboardPen, History, Ruler,
} from 'lucide-react';
import PageHeader from '@/components/PageHeader';
import BlocModal from '@/components/exploitation/BlocModal';
import CampementModal from '@/components/exploitation/CampementModal';
import CompteCampement from '@/components/bilan/CompteCampement';
import { colonnesTravaux } from '@/pages/travaux/colonnes';
import { Card, Badge, Button, DataTable, KpiGrid, ErrorState, Select, Skeleton } from '@/components/ui';
import { ActivitesDuMois, SITUATION_VIDE, Terrain, TravauxDuMois } from '@/components/exploitation/SituationBloc';
import { apercuBlocsService, apercuCampementsService, blocsService, plantationsService, travauxService } from '@/services';
import { formatNumber, formatDate, formatFCFA, formatPeriode } from '@/utils/format';

const TABS = [
  { key: 'travaux', label: 'Travaux et résumé', icon: HardHat },
  { key: 'blocs', label: 'Blocs', icon: Leaf },
  { key: 'compte', label: 'Paiements', icon: Wallet },
  { key: 'info', label: 'Informations', icon: InfoIcon },
];
const TH = 'px-4 py-2.5 text-left text-xs font-medium text-ink-500';
const TD = 'px-4 py-3 text-sm text-ink-700';
const TOUTES = 'toutes';

function Info({ label, children }) {
  return (
    <div>
      <p className="text-xs text-ink-500">{label}</p>
      <div className="mt-0.5 text-sm font-medium text-ink-800">{children}</div>
    </div>
  );
}

const bornes = (periode) => {
  const [a, m] = periode.split('-').map(Number);
  return { date_debut: `${periode}-01`, date_fin: `${periode}-${String(new Date(a, m, 0).getDate()).padStart(2, '0')}` };
};

/** Résumé des mois passés : dépenses de chaque mois (travaux et autres), payé et reste ; un clic affiche les travaux de ce mois. */
function MoisPasses({ mois, choisi, onChoisir, depuisJanvier }) {
  const maxi = Math.max(...mois.map((m) => m.depenses), 1);
  return (
    <Card className="p-4" data-testid="mois-passes">
      <h3 className="flex items-center gap-2 text-sm font-semibold text-ink-800"><History size={16} className="text-forest-600" />Mois passés</h3>
      {depuisJanvier > 0 && <p className="mt-0.5 text-xs text-ink-500">Dépenses depuis janvier : <span className="font-medium tabular-nums text-ink-800">{formatFCFA(depuisJanvier)}</span></p>}
      {!mois.length ? (
        <p className="mt-3 text-sm text-ink-500">Aucune dépense sur les mois précédents.</p>
      ) : (
        <ul className="mt-3 divide-y divide-ink-100">
          {mois.map((m) => (
            <li key={m.periode}>
              <button type="button" onClick={() => onChoisir(m.periode)} aria-pressed={choisi === m.periode}
                className={`w-full rounded-lg px-2 py-2.5 text-left transition-colors hover:bg-cream-50 ${choisi === m.periode ? 'bg-forest-50' : ''}`}>
                <span className="flex items-baseline justify-between gap-2">
                  <span className="text-sm font-medium capitalize text-ink-800">{formatPeriode(m.periode)}</span>
                  <span className="text-sm font-semibold tabular-nums text-ink-900">{formatFCFA(m.depenses)}</span>
                </span>
                <span className="mt-1.5 block h-1.5 overflow-hidden rounded-full bg-ink-100">
                  <span className="block h-full rounded-full bg-forest-500" style={{ width: `${Math.max((m.depenses / maxi) * 100, m.depenses > 0 ? 4 : 0)}%` }} />
                </span>
                <span className="mt-1.5 flex flex-wrap items-center justify-between gap-x-3 text-xs text-ink-500">
                  <span className="tabular-nums">Travaux {formatFCFA(m.travaux)}{m.autres > 0 ? ` · Autres ${formatFCFA(m.autres)}` : ''}</span>
                  {m.reste > 0 ? <span className="font-medium text-earth-700">Reste {formatFCFA(m.reste)}</span> : <span className="text-leaf-700">Soldé</span>}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

/**
 * Fiche d'un campement (21 nov. 2026) : ses statistiques, la liste de ses travaux (par mois) et, à côté, le résumé des
 * dépenses des mois passés. Ses blocs, ses paiements (relevé PDF) et ses informations sont dans les autres onglets.
 */
export default function CampementDetailPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [resume, setResume] = useState(null);
  const [blocs, setBlocs] = useState([]);
  const [plantations, setPlantations] = useState([]);
  const [travaux, setTravaux] = useState([]);
  const [chargeTravaux, setChargeTravaux] = useState(true);
  const [loading, setLoading] = useState(true);
  const [onglet, setOnglet] = useState('travaux');
  const [periode, setPeriode] = useState(''); // '' = mois en cours
  const [fenetre, setFenetre] = useState(null); // 'campement' | 'bloc' | { bloc }

  const charger = useCallback(() => Promise.all([apercuCampementsService.resume(id), blocsService.getAll({ campement_id: id }), apercuBlocsService.liste({ campement_id: id })])
    .then(([r, b, s]) => {
      const parBloc = Object.fromEntries(s.blocs.map((x) => [x.id, x]));
      setResume(r); setBlocs(b.map((x) => ({ ...SITUATION_VIDE, ...parBloc[x.id], ...x })));
    })
    .catch(() => setResume(null))
    .finally(() => setLoading(false)), [id]);

  useEffect(() => {
    charger();
    plantationsService.getAll().then(setPlantations).catch(() => setPlantations([]));
  }, [charger]);

  const courante = resume?.campement.periode;
  const choisie = periode || courante;

  useEffect(() => {
    if (!choisie) return undefined;
    let annule = false;
    setChargeTravaux(true);
    const plage = choisie === TOUTES ? {} : bornes(choisie);
    travauxService.getAll({ campement_id: id, ...plage })
      .then((t) => { if (!annule) setTravaux(t); })
      .catch(() => { if (!annule) setTravaux([]); })
      .finally(() => { if (!annule) setChargeTravaux(false); });
    return () => { annule = true; };
  }, [id, choisie]);

  const optionsMois = useMemo(() => (resume ? [
    { value: resume.campement.periode, label: `${formatPeriode(resume.campement.periode)} · en cours` },
    ...resume.mois_passes.map((m) => ({ value: m.periode, label: formatPeriode(m.periode) })),
    { value: TOUTES, label: 'Toutes les périodes' },
  ] : []), [resume]);

  if (loading) return <div className="space-y-4"><Skeleton className="h-8 w-48" /><Skeleton className="h-32 w-full" /></div>;
  if (!resume) return <ErrorState message="Campement introuvable" onRetry={() => navigate('/campements')} />;
  const c = resume.campement;
  const valides = travaux.filter((t) => t.statut !== 'ANNULE');
  const totalAffiche = valides.reduce((s, t) => s + Number(t.montant_total || 0), 0);
  const libelleChoix = choisie === TOUTES ? 'toutes les périodes' : formatPeriode(choisie);

  return (
    <div className="space-y-4 sm:space-y-5">
      <div className="flex items-center gap-3">
        <Link to="/campements" className="rounded-lg p-2 text-ink-500 transition-colors hover:bg-ink-50" aria-label="Retour">
          <ArrowLeft size={18} />
        </Link>
        <div className="min-w-0 flex-1">
          <PageHeader
            title={c.nom}
            subtitle={`${c.plantation_nom} · Responsable : ${c.responsable_nom || 'non renseigné'}${c.responsable_telephone ? ` (${c.responsable_telephone})` : ''}`}
            icon={TreePine}
            actions={(
              <>
                <Link to={`/rapport-mois?onglet=fiche&campement=${c.id}`}
                  className="btn border border-ink-200 bg-white px-3 py-1.5 text-sm text-ink-700 hover:bg-ink-50">
                  <ClipboardPen size={15} /> Fiche des travaux
                </Link>
                <Button size="sm" variant="outline" onClick={() => setFenetre('bloc')}><Plus size={16} /> Nouveau bloc</Button>
                <Button size="sm" variant="outline" onClick={() => setFenetre('campement')}><Pencil size={15} /> Modifier</Button>
              </>
            )}
          />
        </div>
      </div>

      <KpiGrid items={[
        { label: `Travaux · ${formatPeriode(c.periode)}`, value: formatNumber(c.du_mois), unit: 'FCFA', icon: Wallet, accent: 'forest' },
        { label: 'Dépenses du mois', value: formatNumber(c.depenses_mois), unit: 'FCFA', icon: Receipt, accent: 'olive' },
        { label: 'Payé dans le mois', value: formatNumber(c.paye_mois), unit: 'FCFA', icon: CheckCircle2, accent: 'leaf' },
        { label: 'Reste à payer', value: formatNumber(c.reste), unit: 'FCFA', icon: Hourglass, accent: 'earth' },
        { label: 'Terrain', value: formatNumber(c.superficie), unit: `ha · ${c.nb_blocs} bloc${c.nb_blocs > 1 ? 's' : ''}`, icon: Ruler, accent: 'sage' },
      ]} />

      <div className="flex gap-1 overflow-x-auto border-b border-ink-100 scrollbar-none" role="tablist">
        {TABS.map(({ key, label, icon: Icone }) => (
          <button key={key} type="button" role="tab" aria-selected={onglet === key} onClick={() => setOnglet(key)}
            className={`flex items-center gap-2 whitespace-nowrap border-b-2 px-4 py-2.5 text-sm font-medium transition-colors ${
              onglet === key ? 'border-forest-600 text-forest-700' : 'border-transparent text-ink-500 hover:text-ink-800'}`}>
            <Icone size={16} />{label}
          </button>
        ))}
      </div>

      {onglet === 'travaux' && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,1fr)_21rem] lg:items-start">
          <div className="min-w-0 space-y-3">
            <div className="flex flex-wrap items-end justify-between gap-3">
              <div className="w-full sm:w-72">
                <Select label="Mois affiché" value={choisie} options={optionsMois} onChange={(e) => setPeriode(e.target.value)} />
              </div>
              <p className="text-sm text-ink-600" data-testid="total-travaux">
                {valides.length} travail{valides.length > 1 ? 'x' : ''} · <span className="font-semibold tabular-nums text-ink-900">{formatFCFA(totalAffiche)}</span>
              </p>
            </div>
            <DataTable
              columns={colonnesTravaux}
              data={travaux}
              loading={chargeTravaux}
              searchPlaceholder="Rechercher un travail..."
              searchKeys={['activite', 'bloc_nom']}
              emptyTitle={`Aucun travail sur ${libelleChoix}`}
            />
          </div>
          <aside className="space-y-4">
            <MoisPasses mois={resume.mois_passes} choisi={choisie} onChoisir={setPeriode} depuisJanvier={resume.depenses_annee} />
            {resume.par_activite.length > 0 && (
              <Card className="p-4">
                <h3 className="text-sm font-semibold text-ink-800">Activités · {formatPeriode(c.periode)}</h3>
                <ul className="mt-3 space-y-1.5">
                  {resume.par_activite.slice(0, 6).map((a) => (
                    <li key={a.activite} className="flex items-baseline justify-between gap-2 text-sm">
                      <span className="min-w-0 truncate text-ink-700">{a.activite}</span>
                      <span className="shrink-0 font-medium tabular-nums text-ink-900">{formatFCFA(a.montant)}</span>
                    </li>
                  ))}
                </ul>
              </Card>
            )}
          </aside>
        </div>
      )}

      {onglet === 'compte' && <CompteCampement campementId={c.id} />}

      {onglet === 'blocs' && (
        <Card className="animate-fade-in overflow-x-auto">
          <table className="w-full">
            <thead className="border-b border-ink-100 bg-cream-50/50">
              <tr><th className={TH}>Bloc</th><th className={TH}>Terrain</th><th className={TH}>Travaux du mois</th><th className={TH}>Activités du mois</th><th className={TH}>Statut</th><th className={TH} /></tr>
            </thead>
            <tbody className="divide-y divide-ink-100/60">
              {blocs.length === 0 ? (
                <tr><td colSpan={6} className="px-4 py-8 text-center text-sm text-ink-500">Aucun bloc dans ce campement : créez-en un avec « Nouveau bloc ».</td></tr>
              ) : blocs.map((b) => (
                <tr key={b.id} className="table-row-hover cursor-pointer" onClick={() => navigate(`/blocs/${b.id}`)}>
                  <td className={TD}><span className="font-medium text-ink-800">{b.nom}</span>{b.localisation && <span className="block text-xs text-ink-500">{b.localisation}</span>}</td>
                  <td className={TD}><Terrain row={b} /></td>
                  <td className={TD}><TravauxDuMois row={b} /></td>
                  <td className={TD}><ActivitesDuMois row={b} /></td>
                  <td className={TD}><Badge status={b.actif ? 'active' : 'inactive'}>{b.actif ? 'Actif' : 'Inactif'}</Badge></td>
                  <td className={`${TD} text-right`}>
                    <button type="button" aria-label={`Modifier ${b.nom}`} onClick={(e) => { e.stopPropagation(); setFenetre({ bloc: b }); }}
                      className="rounded-lg p-2 text-ink-500 hover:bg-ink-50"><Pencil size={15} /></button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}

      {onglet === 'info' && (
        <Card className="animate-fade-in p-5">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <Info label="Nom">{c.nom}</Info>
            <Info label="Plantation"><Link to={`/plantations/${c.plantation_id}`} className="text-forest-700 hover:underline">{c.plantation_nom}</Link></Info>
            <Info label="Responsable">{c.responsable_nom || '—'}</Info>
            <Info label="Téléphone du responsable">{c.responsable_telephone || '—'}</Info>
            <Info label="Localisation">{c.localisation || '—'}</Info>
            <Info label="Superficie (somme des blocs)">{c.superficie > 0 ? <span className="tabular-nums">{formatNumber(c.superficie)} ha</span> : '—'}</Info>
            <Info label="Plants">{c.nombre_plantes > 0 ? <span className="tabular-nums">{formatNumber(c.nombre_plantes)}</span> : '—'}</Info>
            <Info label="Statut"><Badge status={c.actif ? 'active' : 'inactive'}>{c.actif ? 'Actif' : 'Inactif'}</Badge></Info>
            <Info label="Dernière saisie"><span className="tabular-nums">{c.derniere_saisie ? formatDate(c.derniere_saisie) : '—'}</span></Info>
          </div>
          {c.description && <p className="mt-4 whitespace-pre-line text-sm text-ink-600">{c.description}</p>}
        </Card>
      )}

      <BlocModal open={fenetre === 'bloc' || !!fenetre?.bloc} onClose={() => setFenetre(null)} bloc={fenetre?.bloc || null}
        campements={[{ id: c.id, nom: c.nom, actif: c.actif }]} campementIdDefaut={c.id} onEnregistre={() => charger()} />
      <CampementModal open={fenetre === 'campement'} onClose={() => setFenetre(null)} campement={c} plantations={plantations}
        onEnregistre={() => charger()} />
    </div>
  );
}
