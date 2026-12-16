const tg = () => (window as any).Telegram?.WebApp?.HapticFeedback

export const haptic = {
  tap:     () => tg()?.impactOccurred('light'),
  medium:  () => tg()?.impactOccurred('medium'),
  success: () => tg()?.notificationOccurred('success'),
  warning: () => tg()?.notificationOccurred('warning'),
  error:   () => tg()?.notificationOccurred('error'),
  select:  () => tg()?.selectionChanged(),
}
