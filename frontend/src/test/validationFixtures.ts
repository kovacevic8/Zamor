import { toApiError, type ApiError } from "@/lib/api/client";

/**
 * A FastAPI 422 validation error as the client builds it from the wire (`{"detail": [{loc, msg,
 * type}]}`), so fixtures go through the same friendly mapping as real responses
 * (src/lib/api/validation.ts) and never carry Pydantic wording as `message`.
 */
export function validationFailure(field: string, type: string, msg: string): ApiError {
  return toApiError(422, { detail: [{ loc: ["body", field], msg, type }] });
}
