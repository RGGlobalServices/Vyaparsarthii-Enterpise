import type { BusinessType } from "@vyaparsarthii/types";
import {
  ApiError, clearSession, getActiveShopId, getTokens, http, refreshTokens, setActiveShopId, setTokens,
  type Tokens,
} from "./client";

export interface SendOtpResponse {
  message: string;
  expires_in: number;
  resend_after: number;
  /** Only set by a development server. */
  debug_otp: string | null;
}

export interface VerifyOtpInput {
  phone: string;
  /** 6 digits */
  otp: string;
  /** The next three are only used (shop_name and business_type required) when the phone is new. */
  name?: string | null;
  shop_name?: string | null;
  business_type?: BusinessType | null;
}

export interface User {
  id: string;
  phone: string;
  name: string | null;
}

export interface Shop {
  id: string;
  name: string;
  business_type: BusinessType;
  phone: string | null;
  address: string | null;
  state: string | null;
  gstin: string | null;
}

export interface MeResponse {
  user: User;
  shops: Shop[];
}

export type LoginResponse = Tokens & MeResponse;

export const authApi = {
  sendOtp: (phone: string) => http.post<SendOtpResponse>("/v1/auth/send-otp", { phone }),

  async verifyOtp(input: VerifyOtpInput): Promise<LoginResponse> {
    const login = await http.post<LoginResponse>("/v1/auth/verify-otp", input);
    setTokens(login);
    const previous = getActiveShopId();
    const shop = login.shops.find((s) => s.id === previous) ?? login.shops[0];
    setActiveShopId(shop?.id ?? null);
    return login;
  },

  /** Rarely needed: requests refresh by themselves after a 401. */
  async refresh(): Promise<Tokens> {
    const tokens = getTokens();
    if (!tokens) throw new ApiError(401, "Not authenticated");
    return refreshTokens(tokens.refresh_token);
  },

  me: () => http.get<MeResponse>("/v1/auth/me"),

  async logout(): Promise<void> {
    try {
      await http.post<void>("/v1/auth/logout");
    } finally {
      clearSession();
    }
  },

  /** True when a session is stored; the server may still reject it. Always false on the server. */
  isAuthenticated: (): boolean => getTokens() !== null,
};
