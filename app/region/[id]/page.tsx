import type { Metadata } from 'next';
import { notFound } from 'next/navigation';
import PlanetApp from '@/components/planet/PlanetApp';
import { REGIONS, regionById } from '@/content/planet';

export function generateStaticParams() {
  return REGIONS.map((r) => ({ id: r.id }));
}

export async function generateMetadata({ params }: { params: Promise<{ id: string }> }): Promise<Metadata> {
  const { id } = await params;
  const r = regionById(id);
  return { title: r ? `${r.name}｜鴨到餃・地理星球` : '鴨到餃・地理星球', description: r ? `${r.lead}（現實對照：${r.like}）` : undefined };
}

export default async function RegionPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!regionById(id)) notFound();
  return <PlanetApp initialRegion={id} />;
}
