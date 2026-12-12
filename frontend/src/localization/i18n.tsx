import { createContext, useContext, useState, type ReactNode } from 'react'
type Language = 'en' | 'mr' | 'kn'
const dictionary: Record<string, [string, string]> = {
  Dashboard: ['डॅशबोर्ड', 'ಡ್ಯಾಶ್‌ಬೋರ್ಡ್'], Branches: ['शाखा', 'ಶಾಖೆಗಳು'], Farmers: ['शेतकरी', 'ರೈತರು'],
  Collections: ['दूध संकलन', 'ಹಾಲು ಸಂಗ್ರಹಣೆ'], Quality: ['गुणवत्ता', 'ಗುಣಮಟ್ಟ'], Pricing: ['दरपत्रक', 'ದರಪಟ್ಟಿ'],
  Settlements: ['देयक हिशोब', 'ಪಾವತಿ ಲೆಕ್ಕ'], Accounting: ['लेखा', 'ಲೆಕ್ಕಪತ್ರ'], 'My profile': ['माझी माहिती', 'ನನ್ನ ವಿವರ'],
  Passbook: ['पासबुक', 'ಪಾಸ್‌ಬುಕ್'], Settings: ['सेटिंग्ज', 'ಸೆಟ್ಟಿಂಗ್‌ಗಳು'], 'Sign out': ['बाहेर पडा', 'ಲಾಗ್ ಔಟ್'],
  'Sign in': ['प्रवेश करा', 'ಲಾಗ್ ಇನ್'], 'Welcome back': ['पुन्हा स्वागत आहे', 'ಮತ್ತೆ ಸ್ವಾಗತ'],
  'Organization ID': ['संस्था आयडी', 'ಸಂಸ್ಥೆ ಐಡಿ'], 'Login ID': ['प्रवेश आयडी', 'ಲಾಗಿನ್ ಐಡಿ'], Password: ['संकेतशब्द', 'ಗುಪ್ತಪದ'],
  'New collection': ['नवीन संकलन', 'ಹೊಸ ಸಂಗ್ರಹಣೆ'], Branch: ['शाखा', 'ಶಾಖೆ'], Farmer: ['शेतकरी', 'ರೈತ'],
  Date: ['दिनांक', 'ದಿನಾಂಕ'], Shift: ['पाळी', 'ಪಾಳಿ'], Morning: ['सकाळ', 'ಬೆಳಗ್ಗೆ'], Evening: ['संध्याकाळ', 'ಸಂಜೆ'],
  Quantity: ['प्रमाण', 'ಪ್ರಮಾಣ'], 'Milk type': ['दुधाचा प्रकार', 'ಹಾಲಿನ ವಿಧ'], Cow: ['गाय', 'ಹಸು'], Buffalo: ['म्हैस', 'ಎಮ್ಮೆ'],
  'Save draft': ['मसुदा जतन करा', 'ಕರಡು ಉಳಿಸಿ'], Cancel: ['रद्द करा', 'ರದ್ದುಮಾಡಿ'], Continue: ['पुढे जा', 'ಮುಂದುವರಿಸಿ'],
  Search: ['शोधा', 'ಹುಡುಕಿ'], Status: ['स्थिती', 'ಸ್ಥಿತಿ'], Draft: ['मसुदा', 'ಕರಡು'],
  Accepted: ['स्वीकृत', 'ಸ್ವೀಕರಿಸಲಾಗಿದೆ'], Held: ['स्थगित', 'ತಡೆಹಿಡಿಯಲಾಗಿದೆ'], Rejected: ['नाकारले', 'ತಿರಸ್ಕರಿಸಲಾಗಿದೆ'],
  Finalized: ['अंतिम', 'ಅಂತಿಮ'], Active: ['सक्रिय', 'ಸಕ್ರಿಯ'], Pending: ['प्रलंबित', 'ಬಾಕಿ'], Posted: ['नोंदवले', 'ದಾಖಲಾಗಿದೆ'],
}
export function translate(language: Language, key: string) { return language === 'en' ? key : dictionary[key]?.[language === 'mr' ? 0 : 1] ?? key }
const Context = createContext<{ lang: Language; setLang: (value: Language) => void; t: (key: string) => string } | null>(null)
export function LanguageProvider({ children }: { children: ReactNode }) {
  const [lang, set] = useState<Language>(() => {
    const saved = localStorage.getItem('smb-language')
    return saved === 'mr' || saved === 'kn' ? saved : 'en'
  })
  function setLang(value: Language) { set(value); localStorage.setItem('smb-language', value); document.documentElement.lang = value }
  return <Context.Provider value={{ lang, setLang, t: key => translate(lang, key) }}>{children}</Context.Provider>
}
export function useLanguage() { const value = useContext(Context); if (!value) throw Error('Language provider missing'); return value }
export function LanguageSelect() {
  const { lang, setLang } = useLanguage()
  return <select aria-label="Language" value={lang} onChange={e => setLang(e.target.value as Language)}>
    <option value="en">English</option><option value="mr">मराठी</option><option value="kn">ಕನ್ನಡ</option>
  </select>
}
