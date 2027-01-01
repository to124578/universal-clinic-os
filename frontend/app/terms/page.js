import Shell from '@/components/Shell';
export const metadata = { title: 'Terms of use', description: 'The terms for using Universal Clinic OS during the pilot.' };
export default function Terms() {
  return <Shell><article className="sec" style={{ maxWidth: 780, margin: '0 auto' }}><div className="notice"><b>Draft for the pilot.</b> Not legal advice. Have a lawyer review it before real use.</div>
    <h1 style={{ marginTop: 16 }}>Terms of use</h1>
    <h2>The service</h2><p>Universal Clinic OS helps patients book visits and clinics manage queues. It does not give medical advice. In an emergency call your local emergency number.</p>
    <h2>Pilot status</h2><p>The service is a pilot and may change or pause. Estimated times are estimates.</p>
    <h2>Using it fairly</h2><p>Give true details, keep your password private and do not book slots you do not intend to use. Clinics are responsible for the accuracy of their doctors, fees and timings.</p>
    <p><a href="/contact">Questions? Contact us.</a></p></article></Shell>;
}
