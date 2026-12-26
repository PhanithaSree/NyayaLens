import axios from "axios";

const client = axios.create({ baseURL: "/api", timeout: 5000 });

export interface Health {
  status: "ok";
  version: string;
}

export async function getHealth(signal?: AbortSignal): Promise<Health> {
  const response = await client.get<Health>("/health", { signal });
  return response.data;
}
