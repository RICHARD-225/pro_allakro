import { useEffect, useRef, useState } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
import { ChevronDown, ClipboardList, CreditCard, FileBarChart, HardHat, Leaf, Sprout, TreePine, Users } from 'lucide-react';

/**
 * « Gestion du quotidien » (21 nov. 2026) : tout ce qu'on utilise chaque jour sur une seule barre de navigation, au lieu
 * d'être éparpillé dans l'application. Les onglets vont du plus utilisé au moins utilisé (de gauche à droite) ; les
 * rapports restent à droite, dans une liste déroulante. Chaque onglet est une vraie page (adresse propre) : Travaux et
 * Dépenses restent aussi dans le menu latéral.
 */
export const ONGLETS_GESTION = [
  { to: '/campements', label: 'Campements', icon: TreePine },
  { to: '/travaux', label: 'Travaux', icon: HardHat },
  { to: '/depenses', label: 'Dépenses', icon: CreditCard },
  { to: '/blocs', label: 'Blocs', icon: Leaf },
  { to: '/personnel', label: 'Personnel', icon: Users },
  { to: '/plantations', label: 'Plantations', icon: Sprout },
];
export const RAPPORTS_GESTION = [
  { to: '/bilan', label: 'Bilan mensuel', icon: FileBarChart },
  { to: '/rapport-mois', label: 'Rapports à imprimer', icon: ClipboardList },
];
/** Adresses qui affichent la barre (les fiches /campements/12, /blocs/3… comprises). */
export const PREFIXES_GESTION = [...ONGLETS_GESTION, ...RAPPORTS_GESTION].map((o) => o.to);
export const dansGestion = (pathname) => PREFIXES_GESTION.some((p) => pathname === p || pathname.startsWith(`${p}/`));

const ONGLET = 'flex shrink-0 items-center gap-2 whitespace-nowrap border-b-2 px-3 py-2.5 text-sm font-medium transition-colors no-tap-highlight sm:px-3.5';
const ACTIF = 'border-forest-600 text-forest-700';
const INACTIF = 'border-transparent text-ink-500 hover:text-ink-800';

function ListeRapports() {
  const { pathname } = useLocation();
  const [ouvert, setOuvert] = useState(false);
  const racine = useRef(null);
  const actif = RAPPORTS_GESTION.some((r) => pathname === r.to || pathname.startsWith(`${r.to}/`));

  useEffect(() => { setOuvert(false); }, [pathname]);
  useEffect(() => {
    if (!ouvert) return undefined;
    const clic = (e) => { if (racine.current && !racine.current.contains(e.target)) setOuvert(false); };
    const touche = (e) => { if (e.key === 'Escape') setOuvert(false); };
    document.addEventListener('mousedown', clic);
    document.addEventListener('keydown', touche);
    return () => { document.removeEventListener('mousedown', clic); document.removeEventListener('keydown', touche); };
  }, [ouvert]);

  return (
    <div ref={racine} className="relative shrink-0">
      <button type="button" aria-haspopup="menu" aria-expanded={ouvert} onClick={() => setOuvert((o) => !o)}
        aria-label="Rapports" className={`${ONGLET} ${actif ? ACTIF : INACTIF}`} data-testid="gestion-rapports">
        <FileBarChart size={16} />
        <span className="hidden sm:inline">Rapports</span>
        <ChevronDown size={14} className={`transition-transform ${ouvert ? 'rotate-180' : ''}`} />
      </button>
      {ouvert && (
        <div role="menu" className="absolute right-0 top-full z-40 mt-1 w-56 rounded-xl border border-ink-100 bg-white py-1 shadow-soft-lg">
          {RAPPORTS_GESTION.map(({ to, label, icon: Icone }) => (
            <NavLink key={to} to={to} role="menuitem"
              className={({ isActive }) => `flex items-center gap-2.5 px-3 py-2.5 text-sm ${isActive ? 'bg-forest-50 text-forest-800' : 'text-ink-700 hover:bg-cream-50'}`}>
              <Icone size={16} className="text-forest-600" />
              {label}
            </NavLink>
          ))}
        </div>
      )}
    </div>
  );
}

export function NavGestion() {
  return (
    <nav aria-label="Gestion du quotidien"
      className="sticky top-0 z-20 -mx-4 -mt-4 mb-4 flex items-stretch gap-2 border-b border-ink-100 bg-cream-100 px-4 pt-2 sm:-mt-6 sm:mb-5 sm:pt-4 lg:-mx-6 lg:px-6">
      <div className="flex min-w-0 flex-1 overflow-x-auto scrollbar-none" role="tablist">
        {ONGLETS_GESTION.map(({ to, label, icon: Icone }) => (
          <NavLink key={to} to={to} role="tab" className={({ isActive }) => `${ONGLET} ${isActive ? ACTIF : INACTIF}`}>
            <Icone size={16} />
            {label}
          </NavLink>
        ))}
      </div>
      <ListeRapports />
    </nav>
  );
}

/** Mise en page commune des pages de la gestion du quotidien : la barre reste, seule la page change. */
export default function GestionLayout() {
  const { pathname } = useLocation();
  return (
    <>
      <NavGestion />
      <div key={pathname} className="page-entree">
        <Outlet />
      </div>
    </>
  );
}
