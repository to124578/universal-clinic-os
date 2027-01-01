import Shell from '@/components/Shell';
export const metadata = { title: 'Privacy policy', description: 'What Universal Clinic OS collects, why, and who can see it.' };
export default function Privacy() {
  return <Shell><article className="sec" style={{ maxWidth: 780, margin: '0 auto' }}><div className="notice"><b>Draft for the pilot.</b> This is plain-language text, not legal advice. Have a lawyer review it before real patients use the service.</div>
    <h1 style={{ marginTop: 16 }}>Privacy policy</h1>
    <h2>What we collect</h2><p>Your name, email and optional phone number; the clinics, doctors and times you book; bills and prescriptions a clinic issues to you. Contact form messages are stored so we can reply.</p>
    <h2>Why we collect it</h2><p>To run your bookings, show your token and queue position, send visit messages, and let you see your own bills and prescriptions.</p>
    <h2>Who can see it</h2><p>You, and the clinic you visit. Platform reviewers see clinic and doctor details, never patient records. The waiting-room screen shows tokens, never names.</p>
    <h2>Security</h2><p>Passwords are stored as one-way hashes, sign-in attempts are limited, and each clinic&apos;s data is separated in the database.</p>
    <h2>Your choices</h2><p>You can ask to see, correct or delete your data from the <a href="/contact">contact page</a>.</p></article></Shell>;
}
