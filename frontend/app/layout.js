import './globals.css';

const site = process.env.NEXT_PUBLIC_SITE_URL || 'https://universal-clinic-os.vercel.app';
export const metadata = {
  metadataBase: new URL(site),
  title: { default: 'Universal Clinic OS: book a clinic token and skip the wait', template: '%s | Universal Clinic OS' },
  description: 'Book a clinic visit with a token and an arrival window, track your queue live, pay and keep your bills and prescriptions in one place.',
  manifest: '/manifest.webmanifest',
  icons: { icon: '/icon.svg', apple: '/icon.svg' },
  openGraph: { title: 'Universal Clinic OS', description: 'Know when to arrive. Skip the long wait.', type: 'website', siteName: 'Universal Clinic OS' },
  twitter: { card: 'summary', title: 'Universal Clinic OS', description: 'Know when to arrive. Skip the long wait.' },
};
export const viewport = { width: 'device-width', initialScale: 1, viewportFit: 'cover', themeColor: '#176b67' };

export default function RootLayout({ children }) {
  return <html lang="en"><body>{children}</body></html>;
}
