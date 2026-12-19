import { createHmac, randomUUID } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { businessDate } from '../src/utils/format'
import { expect, test, type Page } from '@playwright/test'

type Identity = { id: string; password: string; secret: string | null }
type Role = 'admin' | 'manager' | 'farmer' | 'inspector' | 'accountant' | 'first' | 'second' | 'executor' | 'newmanager' | 'reverse'
type Fixture = { organization: string; branch: string; otherBranch: string; otherFarmer: string } & Record<Role, Identity>
const fixturePath = process.env.ERP_E2E_FIXTURE
test.skip(!fixturePath, 'Set ERP_E2E_FIXTURE to a private synthetic fixture from the isolated Flask test server.')
const fixture = fixturePath ? JSON.parse(readFileSync(fixturePath,'utf8')) as Fixture : undefined
test.describe.configure({ mode:'serial' })
const registeredPhone = '+15550102702'
const registeredName = 'Synthetic Browser Farmer'
let registeredPath: string
let farmerCode: string
let collectionPath: string
async function capture(page: Page, path: string) {
  await page.screenshot({ path, fullPage:true })
}
async function verify(page: Page, role: Role) {
  const confirm = page.getByRole('dialog',{name:'Confirm your identity'})
  const identity = fixture![role]
  await confirm.getByLabel('Password',{exact:true}).fill(identity.password)
  await confirm.getByLabel('Authenticator code').fill(authenticator(identity.secret!,1))
  await confirm.getByRole('button',{name:'Verify and continue'}).click()
  await expect(confirm).toBeHidden()
}
async function confirmAction(page: Page, title: string) {
  await page.getByRole('button',{name:title,exact:true}).click()
  const dialog = page.getByRole('dialog',{name:title,exact:true})
  await dialog.getByRole('button',{name:'Continue',exact:true}).click()
  return dialog
}
async function inputFields(form: ReturnType<Page['getByRole']>, fields: Record<string,string>) {
  for (const [label,value] of Object.entries(fields)) await form.getByLabel(label,{exact:true}).fill(value)
}

function authenticator(secret: string, steps = 0) {
  const alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567'
  const bits = [...secret.replace(/=+$/,'')].map(char=>alphabet.indexOf(char).toString(2).padStart(5,'0')).join('')
  const key = Buffer.from(bits.match(/.{8}/g)!.map(byte=>parseInt(byte,2)))
  const counter = Buffer.alloc(8)
  counter.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30000) + steps))
  const hash = createHmac('sha1',key).update(counter).digest()
  return String((hash.readUInt32BE(hash.at(-1)! & 15) & 0x7fffffff) % 1000000).padStart(6,'0')
}
async function fillLogin(page: Page, role: Role, password: string) {
  await page.getByLabel('Organization ID').fill(fixture!.organization)
  await page.getByLabel('Login ID').fill(role)
  await page.getByLabel('Password',{exact:true}).fill(password)
}
async function login(page: Page, role: Role) {
  await page.goto('/')
  const identity = fixture![role]
  await fillLogin(page,role,identity.password)
  if (identity.secret) {
    await page.getByRole('button',{name:'Use an authenticator or recovery code'}).click()
    await page.getByLabel('Verification code').fill(authenticator(identity.secret))
  }
  await page.getByRole('button',{name:'Sign in',exact:true}).click()
  await expect(page.getByRole('heading',{name:'Dashboard',exact:true})).toBeVisible()
}
test('Main Admin MFA, secure refresh, scoped directory and accounting', async ({page,context},info) => {
  await page.goto('/')
  await expect(page.getByRole('heading',{name:'Welcome back'})).toBeVisible()
  await capture(page,info.outputPath('login.png'))
  await login(page,'admin')
  const cookies = await context.cookies()
  expect(cookies.some(c=>c.httpOnly && c.secure && c.sameSite==='Strict' && c.path.includes('/auth'))).toBe(true)
  expect(await page.evaluate(()=>Object.keys(localStorage))).not.toContain('access_token')
  await page.screenshot({path:info.outputPath('admin-dashboard.png'),fullPage:true})
  const rejected = await page.evaluate(async ()=>(await fetch('/api/v1/auth/refresh',{method:'POST',credentials:'same-origin'})).status)
  expect(rejected).toBe(401)
  const rotated = page.waitForResponse(r=>r.url().endsWith('/auth/refresh'))
  await page.reload()
  expect((await rotated).status()).toBe(200)
  await expect(page.getByRole('heading',{name:'Dashboard',exact:true})).toBeVisible()
  await page.getByRole('link',{name:'Branches',exact:true}).click()
  await expect(page.getByText('Sangli Collection Centre',{exact:true}).first()).toBeVisible()
  await page.getByRole('button',{name:'New branch'}).click()
  const form = page.getByRole('dialog',{name:'New branch'})
  const name = 'Browser verification ' + randomUUID().slice(0,8)
  for (const [label,value] of [['Branch name',name],['Contact number','+15550102701'],['Address','Synthetic test address'],['Village','Test village'],['District','Test district'],['State','Maharashtra']]) {
    await form.getByLabel(label,{exact:true}).fill(value)
  }
  await form.getByRole('button',{name:'Continue'}).click()
  const confirm = page.getByRole('dialog',{name:'Confirm your identity'})
  await confirm.getByLabel('Password',{exact:true}).fill(fixture!.admin.password)
  await confirm.getByLabel('Authenticator code').fill(authenticator(fixture!.admin.secret!,1))
  await confirm.getByRole('button',{name:'Verify and continue'}).click()
  await expect(page.getByRole('heading',{name,exact:true})).toBeVisible()
  await page.getByRole('button',{name:'Assign manager',exact:true}).click()
  const assignment = page.getByRole('dialog',{name:'Assign manager'})
  await assignment.getByLabel('Manager account UUID').fill(fixture!.newmanager.id)
  await assignment.getByRole('button',{name:'Continue'}).click()
  await expect(assignment).toBeHidden()
  await expect(await confirmAction(page,'Activate branch')).toBeHidden()
  await expect(page.getByRole('button',{name:'Deactivate branch'})).toBeVisible()
  await page.getByRole('link',{name:'Branches',exact:true}).click()
  await page.getByLabel('Search by code or name').fill(name)
  await page.getByRole('button',{name:'Search',exact:true}).click()
  await expect(page.getByRole('link',{name:new RegExp(name)})).toBeVisible()
  await page.getByRole('link',{name:'Farmers',exact:true}).click()
  await page.getByRole('button',{name:'Register farmer'}).click()
  const registration = page.getByRole('dialog',{name:'Register farmer'})
  await registration.getByLabel('Branch',{exact:true}).selectOption(fixture!.branch)
  await registration.getByLabel('Milk type',{exact:true}).selectOption('cow')
  await inputFields(registration,{'Full name':registeredName,Address:'Test address',Village:'Test village',State:'Maharashtra','Synthetic registered phone':registeredPhone})
  const created = page.waitForResponse(r=>r.url().endsWith('/api/v1/farmers') && r.request().method() === 'POST')
  await registration.getByRole('button',{name:'Continue'}).click()
  const farmer = await created
  expect(farmer.status()).toBe(201)
  farmerCode = (await farmer.json()).data.code
  await expect(page.getByRole('heading',{name:registeredName})).toBeVisible()
  registeredPath = new URL(page.url()).pathname
  await capture(page,info.outputPath('farmer-management.png'))
  await page.getByLabel('Workspace branch').selectOption(fixture!.branch)
  await page.getByRole('link',{name:'Pricing',exact:true}).click()
  await page.getByLabel('Quantity',{exact:true}).fill('10')
  await page.getByLabel('FAT %',{exact:true}).fill('4')
  await page.getByLabel('SNF %').fill('8.5')
  await page.getByRole('button',{name:'Calculate',exact:true}).click()
  await expect(page.getByText('₹392.50',{exact:true})).toBeVisible()
  await capture(page,info.outputPath('pricing.png'))
  await page.getByRole('link',{name:'Accounting',exact:true}).click()
  await page.getByRole('button',{name:'Trial balance'}).click()
  await expect(page.getByText('Balanced',{exact:true})).toBeVisible()
  await capture(page,info.outputPath('accounting.png'))
  await page.getByRole('button',{name:'Sign out',exact:true}).click()
  await expect(page.getByRole('heading',{name:'Welcome back'})).toBeVisible()
  expect((await context.cookies()).some(c=>c.httpOnly && c.path.includes('/auth'))).toBe(false)
})
test('branch isolation, farmer approval, morning and evening intake and quality review', async ({page,browser},info) => {
  test.setTimeout(75_000)
  await login(page,'manager')
  await capture(page,info.outputPath('branch-dashboard.png'))
  await page.goto('/branches/' + fixture!.otherBranch)
  await expect(page.getByRole('alert')).toContainText(/unavailable|do not have access/)
  await page.goto(registeredPath)
  await page.getByRole('button',{name:'Verify farmer'}).click()
  const verification = page.getByRole('dialog',{name:'Verify farmer'})
  await verification.getByLabel('Verification reference').fill('Synthetic browser verification')
  await verification.getByRole('button',{name:'Continue'}).click()
  await verify(page,'manager')
  await expect(verification).toBeHidden()
  await expect(await confirmAction(page,'Activate farmer')).toBeHidden()
  await page.getByRole('link',{name:'Collections',exact:true}).click()
  for (const shift of ['morning','evening']) {
    await page.getByRole('button',{name:'Open shift',exact:true}).click()
    const shiftForm = page.getByRole('dialog',{name:'Open shift'})
    await shiftForm.getByLabel('Shift').selectOption(shift)
    await shiftForm.getByRole('button',{name:'Continue'}).click()
    await expect(page.getByRole('button',{name:'Close ' + shift + ' shift'})).toBeVisible()
  }
  await page.getByRole('button',{name:'New collection'}).click()
  await page.getByLabel('Farmer',{exact:true}).selectOption({label:'E2E-01 · Synthetic Farmer'})
  await page.getByLabel('Quantity',{exact:true}).fill('10')
  await capture(page,info.outputPath('milk-collection.png'))
  await page.getByRole('button',{name:'Save draft'}).click()
  await expect(page.getByRole('heading',{name:'Provisional collection receipt'})).toBeVisible()
  collectionPath = new URL(page.url()).pathname
  await page.getByRole('button',{name:'Record quality readings'}).click()
  const readings = page.getByRole('dialog',{name:'Record quality readings'})
  await readings.getByLabel('FAT %',{exact:true}).fill('4')
  await readings.getByLabel('SNF %').fill('8.5')
  await readings.getByLabel('Temperature').fill('4')
  await readings.getByLabel('Evidence reference').fill('Synthetic quality observation')
  await readings.getByLabel('Added water test').selectOption('false')
  await readings.getByLabel('Adulteration test').selectOption('false')
  const submitted = page.waitForResponse(r=>r.url().endsWith('/quality-readings') && r.request().method() === 'POST')
  await readings.getByRole('button',{name:'Continue'}).click()
  const sample = await submitted
  expect(sample.status()).toBe(201)
  const inspector = await browser.newPage({baseURL:process.env.ERP_E2E_BASE_URL ?? 'https://127.0.0.1:5173',ignoreHTTPSErrors:true})
  try {
    await login(inspector,'inspector')
    await inspector.goto('/quality/' + (await sample.json()).data.id)
    await inspector.getByRole('button',{name:'Review sample'}).click()
    const decision = inspector.getByRole('dialog',{name:'Review sample'})
    await decision.getByLabel('Decision').selectOption('accepted')
    await decision.getByRole('button',{name:'Continue'}).click()
    await verify(inspector,'inspector')
    await expect(decision).toBeHidden()
  } finally { await inspector.close() }
  await page.getByRole('link',{name:'Collections',exact:true}).click()
  await page.locator('main').locator('a[href="' + collectionPath + '"]').click()
  await page.getByRole('button',{name:'Refresh collection'}).click()
  const finalization = await confirmAction(page,'Finalize synthetic collection')
  await expect(finalization).toBeHidden()
  await expect(page.getByRole('heading',{name:'Finalized synthetic receipt'})).toBeVisible()
  await page.evaluate(()=>{window.print=()=>{document.body.dataset.printed='true'}})
  await page.getByRole('button',{name:'Print receipt'}).click()
  await expect(page.locator('body')).toHaveAttribute('data-printed','true')
  await page.emulateMedia({media:'print'})
  await expect(page.getByRole('heading',{name:'Finalized synthetic receipt'})).toBeVisible()
  await page.emulateMedia({media:'screen'})
  await page.getByRole('link',{name:'Collections',exact:true}).click()
  await page.getByRole('button',{name:'New collection'}).click()
  await page.getByLabel('Farmer',{exact:true}).selectOption({label:'E2E-01 · Synthetic Farmer'})
  await page.getByLabel('Shift',{exact:true}).selectOption('evening')
  await page.getByLabel('Quantity',{exact:true}).fill('5')
  await page.getByRole('button',{name:'Save draft'}).click()
  await expect(page.getByRole('heading',{name:'Provisional collection receipt'})).toBeVisible()
  await expect(page.getByText('Evening',{exact:true})).toBeVisible()
})
test('four independent accounts prepare, approve, authorize and post a simulated payment', async ({page,browser},info) => {
  test.setTimeout(100_000)
  const first = await browser.newPage({baseURL:process.env.ERP_E2E_BASE_URL ?? 'https://127.0.0.1:5173',ignoreHTTPSErrors:true})
  const second = await browser.newPage({baseURL:process.env.ERP_E2E_BASE_URL ?? 'https://127.0.0.1:5173',ignoreHTTPSErrors:true})
  const executor = await browser.newPage({baseURL:process.env.ERP_E2E_BASE_URL ?? 'https://127.0.0.1:5173',ignoreHTTPSErrors:true})
  try {
    await login(page,'accountant')
    await page.getByRole('link',{name:'Settlements',exact:true}).click()
    await page.getByRole('button',{name:'Prepare settlement'}).click()
    const prepare = page.getByRole('dialog',{name:'Prepare settlement'})
    const cycles = prepare.getByLabel('Settlement cycle')
    const available = await cycles.locator('option').evaluateAll(options=>options.map(o=>(o as HTMLOptionElement).value))
    const cycle = available.find(day=>day>businessDate())!
    expect(cycle).toBeTruthy()
    await cycles.selectOption(cycle)
    await prepare.getByLabel('Branch for bulk preparation').selectOption(fixture!.branch)
    await prepare.getByLabel('Include overdue earnings').selectOption('true')
    await prepare.getByRole('button',{name:'Continue'}).click()
    await verify(page,'accountant')
    await expect(prepare).toBeHidden()
    await page.getByRole('link',{name:cycle,exact:true}).click()
    const settlement = new URL(page.url()).pathname
    await expect(await confirmAction(page,'Submit settlement')).toBeHidden()
    await capture(page,info.outputPath('settlement.png'))

    await login(first,'first')
    await first.goto(settlement)
    const approval = await confirmAction(first,'First approval')
    await verify(first,'first')
    await expect(approval).toBeHidden()

    await page.getByRole('link',{name:'Settlements',exact:true}).click()
    await page.getByRole('link',{name:cycle,exact:true}).click()
    await page.getByRole('button',{name:'Refresh settlement'}).click()
    await expect(await confirmAction(page,'Create payment request')).toBeHidden()
    await expect(page.getByRole('heading',{name:'Payment details'})).toBeVisible()
    const payment = new URL(page.url()).pathname
    await expect(page.getByRole('button',{name:'Execute simulated payment'})).toHaveCount(0)
    await first.goto(payment)
    await expect(first.getByText('Pending second',{exact:true})).toBeVisible()
    await expect(first.getByRole('button',{name:'Second authorization'})).toHaveCount(0)

    await login(second,'second')
    await second.goto(payment)
    const authorize = await confirmAction(second,'Second authorization')
    await verify(second,'second')
    await expect(authorize).toBeHidden()
    await expect(second.getByRole('button',{name:'Execute simulated payment'})).toHaveCount(0)

    await login(executor,'executor')
    await executor.goto(payment)
    await executor.getByRole('button',{name:'Execute simulated payment'}).click()
    await executor.getByLabel('Simulated provider outcome').selectOption('unknown')
    await executor.getByRole('button',{name:'Confirm simulated execution'}).click()
    await verify(executor,'executor')
    await expect(executor.getByText('Provider outcome requires reconciliation.',{exact:false})).toBeVisible()
    await expect(executor.getByRole('button',{name:'Execute simulated payment'})).toHaveCount(0)
    await expect(executor.getByRole('button',{name:'Retry verified failure'})).toHaveCount(0)
    const receiptResponse = executor.waitForResponse(r=>r.url().endsWith('/receipt') && r.ok())
    await expect(await confirmAction(executor,'Reconcile payment')).toBeHidden()
    const journalId = (await (await receiptResponse).json()).data.journal_id
    await expect(executor.getByRole('heading',{name:'Shree Milk Bank',exact:true})).toBeVisible()
    await expect(executor.getByText('Verified simulated payment receipt')).toBeVisible()
    await expect(executor.getByText('Posted',{exact:true}).first()).toBeVisible()
    await executor.getByRole('link',{name:'Accounting',exact:true}).click()
    await executor.getByRole('button',{name:'Journal entries'}).click()
    await expect(executor.getByText('farmer_payable',{exact:true}).first()).toBeVisible()
    await executor.getByRole('button',{name:'Trial balance'}).click()
    await expect(executor.getByText('Balanced',{exact:true})).toBeVisible()
    await capture(executor,info.outputPath('accounting.png'))
    await page.getByRole('link',{name:'Accounting',exact:true}).click()
    await page.getByRole('button',{name:'Journal entries'}).click()
    const journal = '/accounting/journals/' + journalId
    await page.locator('main a[href="' + journal + '"]').click()
    await page.getByRole('button',{name:'Request reversal'}).click()
    const reversal = page.getByRole('dialog',{name:'Request reversal'})
    await reversal.getByLabel('Reason').fill('Synthetic accounting correction')
    const requested = page.waitForResponse(r=>r.url().endsWith('/reversal-requests') && r.request().method()==='POST')
    await reversal.getByRole('button',{name:'Continue'}).click()
    const requestResponse = await requested
    expect(requestResponse.status()).toBe(201)
    const reversalId = (await requestResponse.json()).data.id
    const reviewer = await browser.newPage({baseURL:process.env.ERP_E2E_BASE_URL ?? 'https://127.0.0.1:5173',ignoreHTTPSErrors:true})
    try {
      await login(reviewer,'reverse')
      await reviewer.goto(journal)
      await reviewer.getByLabel('Reversal request ID').fill(reversalId)
      const applied = reviewer.waitForResponse(r=>r.url().endsWith('/'+reversalId+'/approve'))
      const confirmation = await confirmAction(reviewer,'Independently approve reversal')
      await verify(reviewer,'reverse')
      const reversalResponse = await applied
      expect(reversalResponse.status()).toBe(201)
      expect((await reversalResponse.json()).data.external_payment_changed).toBe(false)
      await expect(confirmation).toBeHidden()
      await executor.goto(payment)
      await expect(executor.getByText('Verified simulated payment receipt')).toBeVisible()
      await expect(executor.getByText('Posted',{exact:true}).first()).toBeVisible()
    } finally { await reviewer.close() }
  } finally {
    await Promise.all([first.close(),second.close(),executor.close()])
  }
})

test('activated farmer completes phone verification and replaces the temporary password', async ({page})=>{
  await page.goto('/')
  await page.getByRole('button',{name:'First-time sign in'}).click()
  await page.getByLabel('Organization ID').fill(fixture!.organization)
  await page.getByLabel('Login ID').fill(farmerCode)
  await page.getByRole('button',{name:'Request verification'}).click()
  await expect(page.getByLabel('Verification token')).toBeVisible()
  const mailbox = fixturePath!.replace(/\.[^\\/.]+$/, '') + '.delivery'
  const delivery = readFileSync(mailbox,'utf8')
  await page.getByLabel('Verification token').fill(delivery)
  await page.getByRole('button',{name:'Verify phone',exact:true}).click()
  const password = 'Synthetic!' + randomUUID()
  await page.getByLabel('Organization ID').fill(fixture!.organization)
  await page.getByLabel('Login ID').fill(farmerCode)
  await page.getByLabel('Temporary password').fill(registeredPhone)
  await page.getByLabel('New password').fill(password)
  await page.getByRole('button',{name:'Replace password'}).click()
  await expect(page.getByText('Password updated. Return to sign in.')).toBeVisible()
  await page.getByRole('button',{name:'Back to sign in'}).click()
  await page.getByLabel('Organization ID').fill(fixture!.organization)
  await page.getByLabel('Login ID').fill(farmerCode)
  await page.getByLabel('Password',{exact:true}).fill(password)
  await page.getByRole('button',{name:'Sign in',exact:true}).click()
  await expect(page.getByRole('heading',{name:'Dashboard'})).toBeVisible()
  await expect(page.getByText(registeredName,{exact:true})).toBeVisible()
})

test('CORS, notification preference and CSV download acceptance', async ({page,request}) => {
  await page.goto('/')
  const identity = fixture!.admin
  await fillLogin(page,'admin',identity.password)
  await page.getByRole('button',{name:'Use an authenticator or recovery code'}).click()
  await page.getByLabel('Verification code').fill(authenticator(identity.secret!))
  const loginResponse = page.waitForResponse(r=>r.url().endsWith('/auth/login') && r.request().method()==='POST')
  await page.getByRole('button',{name:'Sign in',exact:true}).click()
  const loginData = await (await loginResponse).json()
  const accessToken = loginData.data.access_token as string
  const reauthStatus = await page.evaluate(async ({token,password,totp}) => {
    const response = await fetch('/api/v1/auth/reauthenticate', {
      method: 'POST',
      credentials: 'same-origin',
      headers: {
        'Authorization': 'Bearer ' + token,
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({password,totp}),
    })
    return response.status
  }, {
    token: accessToken,
    password: identity.password,
    totp: authenticator(identity.secret!,1),
  })
  expect(reauthStatus).toBe(200)
  const preferenceStatus = await page.evaluate(async token => {
    const response = await fetch('/api/v1/notifications/preferences', {
      method: 'POST',
      credentials: 'same-origin',
      headers: {
        'Authorization': 'Bearer ' + token,
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({category:'browser-synthetic',enabled:false}),
    })
    return response.status
  }, accessToken)
  expect(preferenceStatus).toBe(200)
  await page.evaluate(async () => {
    const response = await fetch('http://127.0.0.1:55017/api/v1/auth/me', {
      method: 'GET',
      credentials: 'include',
    })
    return response.status
  })
  const allowed = await request.get('http://127.0.0.1:55017/api/v1/notifications/monitoring', {
    headers: { Origin: 'https://127.0.0.1:5173' },
  })
  expect(allowed.status()).toBe(401)
  expect(allowed.headers()['access-control-allow-origin']).toBe('https://127.0.0.1:5173')

  const denied = await request.get('http://127.0.0.1:55017/api/v1/notifications/monitoring', {
    headers: { Origin: 'https://evil.example' },
  })
  expect(denied.status()).toBe(401)
  expect(denied.headers()['access-control-allow-origin']).toBeUndefined()

  await page.goto('/accounting')
  await page.getByRole('button',{name:'Collection report',exact:true}).click()
  const downloadPromise = page.waitForEvent('download')
  await page.getByRole('button',{name:'Export authorized CSV',exact:true}).click()
  const download = await downloadPromise
  expect(download.suggestedFilename()).toBe('milk_collections.csv')
  expect(await download.failure()).toBeNull()
})

test('farmer sign-in, mobile navigation and own-record isolation', async ({page},info) => {
  await page.setViewportSize({width:390,height:844})
  await page.goto('/')
  await fillLogin(page,'farmer','invalid-fixture-password')
  await page.getByRole('button',{name:'Sign in',exact:true}).click()
  await expect(page.getByRole('alert')).toContainText('could not be verified')
  await login(page,'farmer')
  await page.screenshot({path:info.outputPath('farmer-mobile.png'),fullPage:true})
  await page.getByRole('button',{name:'Open navigation'}).click()
  await expect(page.getByRole('link',{name:'My profile'})).toBeVisible()
  await expect(page.getByRole('link',{name:'Farmers',exact:true})).toHaveCount(0)
  await page.getByRole('link',{name:'My profile'}).click()
  await expect(page.getByText('Synthetic Farmer',{exact:true}).first()).toBeVisible()
  await page.getByRole('button',{name:'Open navigation'}).click()
  await page.getByRole('link',{name:'Passbook',exact:true}).click()
  await expect(page.getByRole('heading',{name:'Passbook',exact:true})).toBeVisible()
  await expect(page.getByRole('heading',{name:'Verified simulated payments'})).toBeVisible()
  await expect(page.getByText('Posted',{exact:true}).last()).toBeVisible()
  await page.locator('main a[href^="/passbook/receipts/"]').click()
  await expect(page.getByRole('heading',{name:'Verified simulated payment receipt'})).toBeVisible()
  await expect(page.getByRole('heading',{name:'Shree Milk Bank',exact:true})).toBeVisible()
  const language = page.getByRole('combobox',{name:'Language'})
  for (const locale of ['mr','kn','en']) {
    await language.selectOption(locale)
    await expect(page.locator('html')).toHaveAttribute('lang',locale)
  }
  await page.goto('/farmers/' + fixture!.otherFarmer)
  await expect(page.getByText('This page is unavailable for your current access.')).toBeVisible()
  await page.goto('/milk-history/fe2b708d-7bdd-4f97-8be7-76ee065cf652')
  await expect(page.getByRole('alert')).toContainText('unavailable')
})




