export type Lang = 'en' | 'fa'

export const LANGS: Lang[] = ['en', 'fa']

export const dict = {
  en: {
    dir: 'ltr',
    fontClass: 'font-en',
    status: {
      standby: 'STANDBY',
      control: 'CONTROL MODE',
      dock: 'APP DOCK',
      shutter: 'SHUTTER STUDIO',
      shutdown: 'SHUTDOWN',
      connected: 'CONNECTED',
      offline: 'OFFLINE',
      hand: 'hand',
      hands: 'hands',
      noHand: 'no hand',
      hint: 'Show trigger gesture or press V to unlock Vol/Bright',
    },
    control: {
      volume: 'Volume · Right Hand',
      brightness: 'Brightness · Left Hand',
      locked: 'LOCKED',
      active: 'ACTIVE',
      autoLock: 'Auto-lock',
    },
    dock: {
      title: 'App Dock',
      telegram: 'Telegram',
      gemini: 'Gemini AI',
      addApp: 'Add App',
      settings: 'Settings & Shutter',
      close: 'Close',
      launch: 'Launch',
      assigned: 'Assigned',
      pickApp: 'Select an application',
    },
    shutter: {
      title: 'Shutter Studio',
      subtitle: 'Hold pose for 3s to bind',
      cancel: 'Cancel',
      saved: 'GESTURE BOUND',
      recording: 'Recording',
      bindings: 'Bindings',
      actions: {
        toggle_app_menu: 'Open / Close App Dock',
        toggle_control_mode: 'Toggle Vol/Bright Control',
        system_shutdown: 'Safe Shutdown',
        system_lock: 'Lock Workstation',
        toggle_mute: 'Toggle Mute',
      },
    },
    shutdown: {
      title: 'Shutting Down',
      cancel: 'Cancel (ESC / Tap)',
      dryRun: '[DRY-RUN]',
      seconds: 'seconds',
    },
    language: {
      label: 'Language',
      fa: 'فارسی',
      en: 'English',
      switch: 'Switch language',
    },
  },
  fa: {
    dir: 'rtl',
    fontClass: 'font-fa',
    status: {
      standby: 'آماده‌به‌کار',
      control: 'حالت کنترل',
      dock: 'منوی برنامه‌ها',
      shutter: 'استودیوی شاتر',
      shutdown: 'خاموش شدن',
      connected: 'متصل',
      offline: 'آفلاین',
      hand: 'دست',
      hands: 'دست',
      noHand: 'بدون دست',
      hint: 'ژست فعال‌سازی را نشان دهید یا کلید V را بزنید',
    },
    control: {
      volume: 'صدا · دست راست',
      brightness: 'نور صفحه · دست چپ',
      locked: 'قفل',
      active: 'فعال',
      autoLock: 'قفل خودکار',
    },
    dock: {
      title: 'منوی برنامه‌ها',
      telegram: 'تلگرام',
      gemini: 'هوش مصنوعی',
      addApp: 'افزودن برنامه',
      settings: 'تنظیمات و شاتر',
      close: 'بستن',
      launch: 'اجرا',
      assigned: 'انتخاب‌شده',
      pickApp: 'یک برنامه انتخاب کنید',
    },
    shutter: {
      title: 'استودیوی شاتر',
      subtitle: 'برای ثبت، ۳ ثانیه ثابت بمانید',
      cancel: 'انصراف',
      saved: 'ژست ثبت شد',
      recording: 'در حال ضبط',
      bindings: 'اتصال‌ها',
      actions: {
        toggle_app_menu: 'باز / بستن منوی برنامه‌ها',
        toggle_control_mode: 'فعال / غیرفعال کردن کنترل صدا و نور',
        system_shutdown: 'خاموش شدن ایمن',
        system_lock: 'قفل کردن ویندوز',
        toggle_mute: 'بی‌صدا / صدا',
      },
    },
    shutdown: {
      title: 'در حال خاموش شدن',
      cancel: 'انصراف (ESC / لمس)',
      dryRun: '[حالت آزمایشی]',
      seconds: 'ثانیه',
    },
    language: {
      label: 'زبان',
      fa: 'فارسی',
      en: 'English',
      switch: 'تغییر زبان',
    },
  },
} as const

export type Dict = typeof dict.en

export function getDict(lang: Lang): Dict {
  return (dict[lang] ?? dict.en) as unknown as Dict
}

export function detectInitialLang(): Lang {
  try {
    const saved = localStorage.getItem('ga-lang')
    if (saved === 'fa' || saved === 'en') return saved
  } catch {}
  try {
    const nav = (navigator.language || 'en').toLowerCase()
    if (nav.startsWith('fa')) return 'fa'
  } catch {}
  return 'en'
}
