import axios from "axios";

const client = axios.create({ baseURL: "/api", timeout: 5000 });

// Returns { status: "ok", version: string }. The signal can cancel the request.
export async function getHealth(signal) {
  const response = await client.get("/health", { signal });
  return response.data;
}
