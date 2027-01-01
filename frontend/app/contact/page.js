import Shell from '@/components/Shell';
import ContactForm from './ContactForm';
export const metadata = { title: 'Contact', description: 'Send us a question about Universal Clinic OS, registering a clinic or your account.' };
export default function Contact() { return <Shell><div className="sec"><h1>Contact us</h1><p className="lead">We usually reply within two working days.</p><ContactForm /></div></Shell>; }
