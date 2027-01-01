const site = process.env.NEXT_PUBLIC_SITE_URL || 'https://universal-clinic-os.vercel.app';
export default function sitemap() {
  return ['', '/for-clinics', '/pricing', '/faq', '/contact', '/start', '/login', '/register', '/register-clinic', '/privacy', '/terms'].map(function (p) { return { url: site + p, changeFrequency: 'monthly' }; });
}
