/* Переиспользуемые skeleton-блоки */

function Bone({ w = '100%', h = 16, r = 8, mb = 0 }: { w?: string | number; h?: number; r?: number; mb?: number }) {
  return (
    <div className="skeleton" style={{ width: w, height: h, borderRadius: r, marginBottom: mb, flexShrink: 0 }} />
  )
}

/* Dashboard skeleton */
export function DashboardSkeleton() {
  return (
    <div style={{ padding: '16px 16px 0' }}>
      {/* Balance card */}
      <div style={{ background: 'var(--surface)', borderRadius: 22, padding: 20, marginBottom: 12 }}>
        <Bone w={100} h={12} r={6} mb={14} />
        <Bone w={180} h={36} r={8} mb={16} />
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 8 }}>
          <Bone h={52} r={12} />
          <Bone h={52} r={12} />
          <Bone h={52} r={12} />
        </div>
      </div>
      {/* Chart */}
      <div style={{ background: 'var(--surface)', borderRadius: 20, padding: 18, marginBottom: 12 }}>
        <Bone w={160} h={14} r={6} mb={16} />
        <Bone h={130} r={10} />
      </div>
      {/* Recent tx */}
      <div style={{ background: 'var(--surface)', borderRadius: 20, padding: '14px 16px', marginBottom: 12 }}>
        <Bone w={140} h={14} r={6} mb={14} />
        {[0,1,2].map(i => (
          <div key={i} style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 12 }}>
            <Bone w={36} h={36} r={10} />
            <div style={{ flex: 1 }}>
              <Bone w="60%" h={12} r={6} mb={6} />
              <Bone w="40%" h={10} r={5} />
            </div>
            <Bone w={60} h={14} r={6} />
          </div>
        ))}
      </div>
    </div>
  )
}

/* List skeleton (Debts / Credits / Transactions) */
export function ListSkeleton({ rows = 4 }: { rows?: number }) {
  return (
    <div style={{ padding: '0 16px' }}>
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} style={{
          background: 'var(--surface)', borderRadius: 18,
          padding: '14px 16px', marginBottom: 10,
          display: 'flex', alignItems: 'center', gap: 12,
        }}>
          <Bone w={46} h={46} r={14} />
          <div style={{ flex: 1 }}>
            <Bone w="55%" h={13} r={6} mb={8} />
            <Bone w="35%" h={10} r={5} />
          </div>
          <Bone w={70} h={18} r={6} />
        </div>
      ))}
    </div>
  )
}
