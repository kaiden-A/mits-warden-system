export interface Warden {
  id: string;
  email: string;
  name: string;
  roles: string[];
  is_admin: boolean;
  is_warden: boolean;
  hostel: string | null;
  status: string;
  report_count: number;
  last_submission: string | null;
}

export interface DelegatedUser {
  id: string;
  displayName: string;
  email: string;
  state: string;
  roles: string[];
}

export interface AddWardenPayload {
  user_id: string;
  name: string;
  email: string;
  state: string;
  hostel: string;
}

export interface UpdateWardenPayload {
  hostel: string;
}
