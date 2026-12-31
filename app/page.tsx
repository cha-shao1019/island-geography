import type { Metadata } from 'next';
import PlanetApp from '@/components/planet/PlanetApp';

export const metadata: Metadata = {
  title: '鴨到餃・地理星球',
  description: '高中地理互動星球：四塊大陸、十六種氣候、十三個對到 108 課綱的區域，從太空一路拉近到家鄉島的河口。',
};

export default function Home() {
  return <PlanetApp />;
}
