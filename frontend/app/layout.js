import './globals.css';

export const metadata = {
  title: 'Universal Clinic OS',
  description: 'Book a clinic visit with a token and an arrival time, track your queue live, pay and download your bill.',
  manifest: '/manifest.webmanifest',
  icons: { icon: '/icon.svg', apple: '/icon.svg' },
};
export const viewport = { width: 'device-width', initialScale: 1, viewportFit: 'cover', themeColor: '#176b67' };

export default function RootLayout({ children }) {
  return <html lang="en"><body>{children}</body></html>;
}
