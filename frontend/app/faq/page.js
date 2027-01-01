import Shell from '@/components/Shell';
import { Accordion } from '@/components/ui';
export const metadata = { title: 'FAQ', description: 'Answers about tokens, arrival windows, payments, privacy and registering a clinic.' };
const QA = [
  ['How does the token work?', 'When you book a slot you get a token number straight away. It is reserved with the slot, so nobody else can take it.'],
  ['Is the arrival time exact?', 'No, it is an estimate that updates live as the queue moves. You also get a window, so arrive inside it.'],
  ['How do I pay?', 'Pay by scanning the clinic UPI QR, or pay cash or card at the desk. The clinic marks the bill paid and you see the receipt in your account.'],
  ['Who can see my records?', 'Only you and the clinic you visited. Platform reviewers see clinic and doctor details, never patient records.'],
  ['I forgot my password', 'Use the Forgot password page. If email delivery is not switched on yet, contact us and we will help.'],
  ['How do I list my clinic?', 'Register your clinic, add doctors and timings, then send it for verification. Patients can book once it is verified.'],
  ['Is it really free?', 'Yes, during the pilot. See the pricing page for details.'],
];
export default function Faq() {
  const ld = { '@context': 'https://schema.org', '@type': 'FAQPage', mainEntity: QA.map(function (q) { return { '@type': 'Question', name: q[0], acceptedAnswer: { '@type': 'Answer', text: q[1] } }; }) };
  return <Shell><div className="sec" style={{ maxWidth: 760, margin: '0 auto' }}><script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(ld) }} />
    <h1>Frequently asked questions</h1><p className="muted">Cannot find your answer? <a href="/contact">Contact us</a>.</p><Accordion items={QA} /></div></Shell>;
}
