
import '@testing-library/jest-dom/vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { FieldsForm } from '../src/components/ui'
import { visibleNavigation } from '../src/layouts/Workspace'
import { LanguageProvider, LanguageSelect, translate } from '../src/localization/i18n'
import { decimalPattern, PrintReceipt, readingsPayload } from '../src/features/collections/Collections'
import type { Receipt } from '../src/types/domain'

afterEach(()=>{cleanup();localStorage.clear()})
it('shows only navigation returned as eligible by the backend',()=>{
  const farmer = visibleNavigation({own_profile:true,own_collections:true,own_finance:true}).map(x=>x.path)
  expect(farmer).toEqual(['/','/profile','/milk-history','/passbook','/settings'])
})
it('validates decimal readings and demands SNF or CLR',async()=>{
  const submit = vi.fn()
  render(<LanguageProvider><FieldsForm label="Record" fields={[{name:'fat',label:'FAT %',pattern:decimalPattern}]} submit={submit}/></LanguageProvider>)
  fireEvent.change(screen.getByLabelText('FAT %'),{target:{value:'invalid'}})
  fireEvent.click(screen.getByRole('button',{name:'Record'}))
  expect(await screen.findByText('Check this value.')).toBeVisible()
  expect(submit).not.toHaveBeenCalled()
  expect(()=>readingsPayload({fat:'4'})).toThrow('SNF or a CLR reading')
  expect(readingsPayload({fat:'4',clr:'28',added_water:'false',adulteration:'true'})).toEqual({fat:'4',clr:'28',added_water:false,adulteration:true})
})
it('switches English, Marathi and Kannada through the language control',async()=>{
  render(<LanguageProvider><LanguageSelect/></LanguageProvider>)
  const selector = screen.getByRole('combobox')
  fireEvent.change(selector,{target:{value:'mr'}})
  await waitFor(()=>expect(document.documentElement.lang).toBe('mr'))
  fireEvent.change(selector,{target:{value:'kn'}})
  await waitFor(()=>expect(document.documentElement.lang).toBe('kn'))
  expect(translate('kn','Dashboard')).not.toBe('Dashboard')
  expect(translate('en','Dashboard')).toBe('Dashboard')
})
it('renders provisional and finalized receipts from the returned status',()=>{
  const value:Receipt = {id:'1',branch_id:'2',farmer_id:'3',version:1,date:'2026-12-12',shift:'morning',milk_type:'cow',quantity:'10',unit:'L',status:'draft',receipt_type:'provisional',receipt_number:'SYN-001',farmer_code:'F001',farmer_name:'Example Farmer'}
  const { rerender } = render(<LanguageProvider><PrintReceipt value={value}/></LanguageProvider>)
  expect(screen.getByRole('heading',{name:'Provisional collection receipt'})).toBeVisible()
  rerender(<LanguageProvider><PrintReceipt branchName="Test branch" value={{...value,receipt_type:'synthetic_finalized',status:'finalized',payable:'392.50'}}/></LanguageProvider>)
  expect(screen.getByRole('heading',{name:'Finalized synthetic receipt'})).toBeVisible()
  expect(screen.getByText('₹392.50')).toBeVisible()
})


