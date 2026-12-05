export type Role = "admin" | "member";

export interface User {
  id: number;
  username: string;
  role: Role;
  is_active: boolean;
  created_at: string;
}

export interface Project {
  id: number;
  name: string;
  slug: string;
  repo_url: string;
  branch: string;
  target_dir: string;
  domain: string | null;
  upstream_port: number;
  upstream_service: string | null;
  upstream_container: string | null;
  db_url: string | null;
  status: "idle" | "deploying" | "active" | "error" | string;
  last_deploy_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface Deployment {
  id: number;
  project_id: number;
  user_id: number | null;
  repo_url: string;
  branch: string;
  action: string;
  reset_db: boolean;
  wipe_volumes: boolean;
  status: "running" | "success" | "failed" | string;
  commit_sha: string | null;
  started_at: string;
  finished_at: string | null;
}
