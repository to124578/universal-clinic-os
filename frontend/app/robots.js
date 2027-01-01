const site = process.env.NEXT_PUBLIC_SITE_URL || 'https://universal-clinic-os.vercel.app';
export default function robots() {
  return { rules: [{ userAgent: '*', allow: '/', disallow: ['/patient', '/doctor', '/owner', '/reception', '/reviewer', '/pay/', '/reset', '/board/'] }], sitemap: site + '/sitemap.xml' };
}
