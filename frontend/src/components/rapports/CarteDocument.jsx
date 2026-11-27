import { Card } from '@/components/ui';

/**
 * Une carte par document à imprimer (21 nov. 2026) : son titre, à qui il est destiné, quand l'imprimer, ses réglages
 * (children) puis, en bas, un résumé de ce qui sera imprimé et le bouton d'impression (action).
 * cible : la carte est mise en avant quand on arrive depuis un lien direct (fiche d'un campement…).
 */
export default function CarteDocument({ id, icone: Icone, titre, pour, moment, resume, action, cible = false, children, className = '' }) {
  return (
    <Card id={`doc-${id}`} className={`scroll-mt-24 p-5 sm:p-6 animate-fade-in ${cible ? 'ring-2 ring-forest-300' : ''} ${className}`} data-testid={`doc-${id}`}>
      <div className="flex items-start gap-4">
        <div className="hidden h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-forest-50 sm:flex"><Icone size={22} className="text-forest-600" /></div>
        <div className="min-w-0 flex-1 space-y-4">
          <div>
            <h3 className="section-titre">{titre}</h3>
            <p className="mt-1 flex flex-wrap items-center gap-1.5 text-xs text-ink-500">
              <span className="rounded-full bg-forest-50 px-2 py-0.5 font-medium text-forest-700">{pour}</span>
              <span className="rounded-full bg-cream-100 px-2 py-0.5">{moment}</span>
            </p>
          </div>
          {children}
          <div className="flex flex-col gap-2 border-t border-ink-200/70 pt-4 sm:flex-row sm:items-center sm:justify-between">
            <span className="min-w-0 text-sm text-ink-500">{resume}</span>
            <div className="flex shrink-0 flex-wrap items-center gap-2">{action}</div>
          </div>
        </div>
      </div>
    </Card>
  );
}
