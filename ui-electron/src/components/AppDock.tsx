import React from 'react'
import { motion } from 'framer-motion'

const TelegramIcon = ({ className = '' }: any) => (
  <svg viewBox="0 0 35 36" className={className} fill="currentColor">
    <path d="M2.358 12.525C13.128 7.787 27.066 2.01 28.99 1.211C34.036 -0.882 35.585 -0.481 34.812 4.153C34.258 7.484 32.658 18.512 31.383 25.376C30.626 29.447 28.929 29.929 26.259 28.168C24.976 27.321 18.496 23.036 17.09 22.03C15.806 21.113 14.036 20.01 16.256 17.838C17.046 17.064 22.226 12.119 26.261 8.269C26.79 7.764 26.126 6.933 25.515 7.339C20.076 10.945 12.535 15.952 11.576 16.604C10.126 17.588 8.733 18.04 6.233 17.322C4.345 16.779 2.5 16.132 1.782 15.886C-0.984 14.936 -0.327 13.706 2.358 12.525Z" />
  </svg>
)

const SparkleIcon = ({ className = '' }: any) => (
  <svg viewBox="0 0 35 35" className={className} fill="currentColor">
    <path d="M34.328 16.801L33.571 16.77L33.57 16.77C25.294 16.445 18.555 9.706 18.23 1.43L18.199 0.673C18.185 0.297 17.876 0 17.5 0C17.124 0 16.815 0.297 16.801 0.672L16.77 1.43C16.444 9.706 9.706 16.444 1.429 16.77L0.672 16.801C0.297 16.815 0 17.124 0 17.5C0 17.876 0.297 18.185 0.673 18.199L1.43 18.229C9.706 18.556 16.444 25.294 16.77 33.57L16.801 34.328C16.815 34.703 17.124 35 17.5 35C17.876 35 18.185 34.703 18.199 34.328L18.23 33.57C18.556 25.294 25.294 18.556 33.57 18.229L34.327 18.199C34.703 18.185 35 17.876 35 17.5C35 17.124 34.703 16.815 34.328 16.801Z" />
  </svg>
)

const PlusIcon = ({ className = '' }: any) => (
  <svg viewBox="0 0 35 35" className={className} fill="currentColor">
    <path d="M17.473 0C16.458 0.015 15.647 0.85 15.661 1.865L15.661 15.66L1.866 15.66C1.202 15.65 0.585 15.999 0.251 16.572C-0.084 17.145 -0.084 17.853 0.251 18.426C0.585 18.999 1.202 19.348 1.866 19.338L15.661 19.338L15.661 33.134C15.651 33.797 16 34.414 16.573 34.748C17.146 35.083 17.854 35.083 18.427 34.748C19 34.414 19.349 33.797 19.339 33.134L19.339 19.338L33.134 19.338C33.798 19.348 34.415 18.999 34.749 18.426C35.084 17.853 35.084 17.145 34.749 16.572C34.415 15.999 33.798 15.65 33.134 15.66L19.339 15.66L19.339 1.865C19.346 1.368 19.152 0.889 18.8 0.538C18.449 0.187 17.97 -0.007 17.473 0Z" />
  </svg>
)

const GearIcon = ({ className = '' }: any) => (
  <svg viewBox="0 0 36 37" className={className} fill="currentColor">
    <path d="M31.411 20.473C30.755 19.992 30.364 19.221 30.364 18.407C30.364 17.594 30.755 16.822 31.41 16.343L34.436 14.124C34.919 13.769 35.118 13.145 34.93 12.576C34.151 10.235 32.918 8.1 31.266 6.228C30.868 5.78 30.227 5.638 29.679 5.879L26.27 7.377C25.528 7.705 24.663 7.658 23.959 7.251C23.255 6.844 22.783 6.12 22.693 5.313L22.284 1.571C22.218 0.976 21.775 0.491 21.189 0.37C18.803 -0.118 16.295 -0.126 13.867 0.361C13.277 0.48 12.833 0.965 12.768 1.563L12.362 5.281C12.273 6.089 11.8 6.813 11.095 7.219C10.391 7.626 9.529 7.674 8.784 7.346L5.357 5.839C4.813 5.599 4.17 5.738 3.772 6.186C2.115 8.05 0.877 10.183 0.09 12.522C-0.102 13.09 0.097 13.718 0.581 14.073L3.589 16.278C4.245 16.76 4.636 17.532 4.636 18.345C4.636 19.158 4.245 19.93 3.59 20.41L0.564 22.629C0.081 22.983 -0.118 23.607 0.07 24.176C0.849 26.517 2.082 28.653 3.734 30.524C4.132 30.974 4.775 31.116 5.321 30.873L8.73 29.375C9.472 29.048 10.336 29.095 11.041 29.502C11.745 29.908 12.217 30.632 12.307 31.44L12.716 35.181C12.782 35.777 13.225 36.262 13.811 36.382C15.018 36.628 16.259 36.753 17.5 36.753C18.711 36.753 19.933 36.631 21.132 36.39C21.722 36.272 22.166 35.787 22.231 35.188L22.638 31.471C22.727 30.662 23.2 29.938 23.905 29.532C24.609 29.127 25.472 29.079 26.216 29.405L29.643 30.912C30.188 31.154 30.83 31.014 31.228 30.566C32.885 28.701 34.123 26.569 34.91 24.229C35.102 23.661 34.903 23.034 34.419 22.678L31.411 20.473ZM17.5 24.808C13.948 24.808 11.068 21.928 11.068 18.376C11.068 14.824 13.948 11.944 17.5 11.944C21.052 11.944 23.932 14.824 23.932 18.376C23.932 21.928 21.052 24.808 17.5 24.808Z" />
  </svg>
)

const CloseIcon = ({ className = '' }: any) => (
  <svg viewBox="0 0 35 35" className={className} fill="currentColor">
    <path d="M32.896 0.001C32.353 0.013 31.837 0.241 31.461 0.633L17.5 14.594L3.538 0.633C3.151 0.235 2.619 0.01 2.063 0.011C1.227 0.012 0.475 0.519 0.161 1.294C-0.153 2.068 0.033 2.956 0.632 3.539L14.593 17.5L0.632 31.462C0.095 31.977 -0.121 32.743 0.067 33.463C0.254 34.183 0.817 34.746 1.537 34.933C2.257 35.121 3.023 34.905 3.538 34.368L17.5 20.407L31.461 34.368C31.976 34.905 32.742 35.121 33.462 34.933C34.182 34.746 34.745 34.183 34.933 33.463C35.12 32.743 34.904 31.977 34.367 31.462L20.406 17.5L34.367 3.539C34.979 2.952 35.168 2.049 34.842 1.266C34.517 0.483 33.744 -0.019 32.896 0.001Z" />
  </svg>
)

const ICONS = [TelegramIcon, SparkleIcon, PlusIcon, PlusIcon, PlusIcon, GearIcon]

export default function AppDock({ state, send, handHoverId, t }: any) {
  const slots = state?.dock_slots || []
  const defaultLabels = [
    t.dock.telegram,
    t.dock.gemini,
    t.dock.addApp,
    t.dock.addApp,
    t.dock.addApp,
    t.dock.settings,
  ]
  const labels = slots.map((s: any, i: number) => s?.name || defaultLabels[i])

  const handleClick = async (i: number) => {
    if (i === 5) { send({ action: 'start_shutter' }); return }
    const slot = slots[i]
    if (i >= 2 && i <= 4 && (!slot || !slot.path)) {
      const res = await (window as any).electronAPI?.pickApp()
      if (res?.path) send({ action: 'assign_slot', index: i, path: res.path, icon: res.icon })
      return
    }
    send({ action: 'trigger_slot', index: i })
  }

  return (
    // The dock row keeps the exact Screen.svg geometry (always LTR ordering).
    <div dir="ltr" className="fixed inset-x-0 top-0 z-40 flex flex-col items-center">
      {/* Top dark blurred aura (matches Screen.svg) */}
      <div className="pointer-events-none absolute -top-24 left-1/2 h-56 w-[906px] -translate-x-1/2 rounded-full bg-gradient-to-b from-[#292929] to-black opacity-70 blur-[25px]" />
      {/* Ambient glow behind the glass dock */}
      <div className="pointer-events-none absolute top-[34px] left-1/2 h-40 w-[820px] -translate-x-1/2 rounded-full bg-cyan-400/10 blur-[60px]" />

      <motion.div
        className="glass-panel relative mt-[54px] flex items-center gap-[64px] rounded-[44px] px-10 py-5"
        initial="hidden"
        animate="show"
        variants={{ show: { transition: { staggerChildren: 0.045 } } }}
      >
        {/* frosted grain texture */}
        <div className="glass-noise pointer-events-none absolute inset-0 z-0 rounded-[44px] opacity-[0.16]" />
        <div className="relative z-10 flex items-center gap-[64px]">
        {Array.from({ length: 6 }).map((_, i) => {
          const Icon = ICONS[i]
          const hovered = handHoverId === `dock-${i}`
          const assigned = slots[i]?.iconDataUrl
          return (
            <motion.div key={i} className="relative flex flex-col items-center">
              <motion.button
                data-interactive="true"
                data-id={`dock-${i}`}
                data-hand-hover={hovered}
                variants={{ hidden: { opacity: 0, y: -24, scale: 0.8 }, show: { opacity: 1, y: 0, scale: 1 } }}
                transition={{ type: 'spring', stiffness: 380, damping: 26 }}
                whileHover={{ scale: 1.14 }}
                animate={hovered ? { scale: 1.14 } : { scale: 1 }}
                onClick={() => handleClick(i)}
                title={labels[i]}
                className="dock-squircle flex h-[96px] w-[96px] items-center justify-center text-zinc-800"
              >
                {assigned ? (
                  <img src={assigned} alt={labels[i]} className="h-12 w-12 object-contain" />
                ) : (
                  <Icon className="h-9 w-9" />
                )}
                {hovered && (
                  <span className="pointer-events-none absolute inset-0 rounded-[22px] ring-4 ring-cyan-300/70 shadow-[0_0_40px_rgba(34,211,238,0.55)]" />
                )}
              </motion.button>
              {hovered && (
                <motion.div
                  layoutId="dock-label"
                  dir={t.dir}
                  className="pointer-events-none absolute -bottom-9 whitespace-nowrap rounded-full border border-white/20 bg-black/70 px-3 py-1 text-xs text-white backdrop-blur-xl"
                >
                  {labels[i]}
                </motion.div>
              )}
            </motion.div>
          )
        })}
        </div>
      </motion.div>

      {/* Bottom-center close button */}
      <motion.button
        data-interactive="true"
        data-id="dock-close"
        data-hand-hover={handHoverId === 'dock-close'}
        whileHover={{ scale: 1.14 }}
        animate={handHoverId === 'dock-close' ? { scale: 1.14 } : { scale: 1 }}
        onClick={() => send({ action: 'set_mode', mode: 'STANDBY' })}
        title={t.dock.close}
        className="dock-squircle relative mt-[40px] flex h-[72px] w-[72px] items-center justify-center text-zinc-700"
      >
        <CloseIcon className="h-7 w-7" />
        {handHoverId === 'dock-close' && (
          <span className="pointer-events-none absolute inset-0 rounded-[22px] ring-4 ring-cyan-300/70" />
        )}
      </motion.button>
    </div>
  )
}
