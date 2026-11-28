import type { SeverityStatistics } from '../../types/review'

interface SeverityStatsBarProps {
  statistics: SeverityStatistics
}

const STAT_ITEMS: Array<{
  key: keyof Omit<SeverityStatistics, 'total'>
  label: string
  classes: string
}> = [
  {
    key: 'critical',
    label: 'Critical',
    classes: 'border-red-800/70 bg-red-950/60 text-red-300',
  },
  {
    key: 'high',
    label: 'High',
    classes: 'border-orange-800/70 bg-orange-950/60 text-orange-300',
  },
  {
    key: 'medium',
    label: 'Medium',
    classes: 'border-amber-800/70 bg-amber-950/60 text-amber-300',
  },
  {
    key: 'low',
    label: 'Low',
    classes: 'border-sky-800/70 bg-sky-950/60 text-sky-300',
  },
  {
    key: 'info',
    label: 'Info',
    classes: 'border-gray-700 bg-gray-800/60 text-gray-300',
  },
]

export function SeverityStatsBar({ statistics }: SeverityStatsBarProps) {
  return (
    <div className="grid grid-cols-3 sm:grid-cols-6 gap-2">
      <div className="rounded-md border border-gray-700 bg-gray-950 px-3 py-2 text-center">
        <div className="text-[11px] uppercase tracking-wider text-gray-400">
          Total
        </div>
        <div className="text-lg font-bold text-white">{statistics.total}</div>
      </div>

      {STAT_ITEMS.map((item) => (
        <div
          key={item.key}
          className={`rounded-md border px-3 py-2 text-center ${item.classes}`}
        >
          <div className="text-[11px] uppercase tracking-wider opacity-80">
            {item.label}
          </div>
          <div className="text-lg font-bold">{statistics[item.key]}</div>
        </div>
      ))}
    </div>
  )
}
