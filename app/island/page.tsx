import type { Metadata } from 'next';
import IslandApp from '@/components/IslandApp';

export const metadata: Metadata = {
  title: '家鄉島｜蓋婭・地理星球',
  description: '蓋婭星球上的家鄉島：在一座 3D 島嶼上看懂地形、產業、人文、板塊、季風與洋流。',
};

export default function IslandPage() {
  return <IslandApp />;
}
