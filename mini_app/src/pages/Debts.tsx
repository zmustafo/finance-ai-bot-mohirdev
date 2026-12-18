import { useState } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import List from './debts/List'
import Person from './debts/Person'

/* ═══════════════════════════════════════════════════════
   КОРНЕВОЙ КОМПОНЕНТ: переключает список / детальный вид
═══════════════════════════════════════════════════════ */
export default function Debts() {
  const [selected, setSelected] = useState<string | null>(null)

  return (
    <AnimatePresence mode="wait">
      {selected === null ? (
        <motion.div
          key="list"
          initial={{ opacity: 0, x: -20 }}
          animate={{ opacity: 1, x: 0 }}
          exit={{ opacity: 0, x: -20 }}
          transition={{ duration: 0.2 }}
        >
          {/* лист «Новый долг» открывает сам список: pages/debts/AddDebtSheet.tsx */}
          <List onSelect={name => setSelected(name)} />
        </motion.div>
      ) : (
        <motion.div
          key={`detail-${selected}`}
          initial={{ opacity: 0, x: 20 }}
          animate={{ opacity: 1, x: 0 }}
          exit={{ opacity: 0, x: 20 }}
          transition={{ duration: 0.2 }}
        >
          <Person personName={selected} onBack={() => setSelected(null)} />
        </motion.div>
      )}
    </AnimatePresence>
  )
}
