import React from 'react'
import {
  Bar,
  BarChart,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import type { FactorContribution } from '../../types/api'

export const FactorContributionBar: React.FC<{ items: FactorContribution[] }> = ({ items }) => {
  const data = items.map((i) => ({
    name: i.short_code,
    fullName: i.name,
    contribution: Number(i.contribution.toFixed(4)),
  }))

  return (
    <div className="h-56 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 10, right: 16, left: -12, bottom: 0 }}>
          <XAxis dataKey="name" tick={{ fontSize: 12, fill: '#475569' }} />
          <YAxis tick={{ fontSize: 11, fill: '#64748b' }} domain={[-0.3, 0.3]} />
          <Tooltip
            formatter={(val: number) => [`${val >= 0 ? '+' : ''}${val.toFixed(4)}`, 'Weighted Contribution']}
            labelFormatter={(_, payload) => payload?.[0]?.payload?.fullName ?? ''}
            contentStyle={{ fontSize: 12, borderRadius: 8, borderColor: '#e2e8f0' }}
          />
          <ReferenceLine y={0} stroke="#94a3b8" />
          <Bar dataKey="contribution" radius={[4, 4, 0, 0]}>
            {data.map((entry) => (
              <Cell
                key={entry.name}
                fill={entry.contribution >= 0 ? '#10b981' : '#f43f5e'}
              />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}
