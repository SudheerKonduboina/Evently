import { CheckCircle2, QrCode, XCircle } from "lucide-react";
import { useState, type FormEvent } from "react";

import { Alert } from "../../../components/feedback/Alert";
import { PageHeader } from "../../../components/feedback/PageHeader";
import { Button } from "../../../components/ui/Button";
import { Card } from "../../../components/ui/Card";
import { Input } from "../../../components/ui/Input";
import type { TicketVerificationResult } from "../../../types/booking";
import { normalizeApiError } from "../../../utils/errors";
import { formatEventDateTime } from "../../../utils/formatters";
import { verifyTicketToken } from "../../bookings/services/bookings.service";

export function AdminVerifyTicketPage() {
  const [token, setToken] = useState("");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [isVerifying, setIsVerifying] = useState(false);
  const [result, setResult] = useState<TicketVerificationResult | null>(null);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    const trimmed = token.trim();
    if (!trimmed) {
      setErrorMessage("Paste or scan a QR ticket token to verify.");
      return;
    }

    setErrorMessage(null);
    setIsVerifying(true);
    try {
      const response = await verifyTicketToken(trimmed);
      setResult(response);
    } catch (error) {
      setErrorMessage(normalizeApiError(error).message);
    } finally {
      setIsVerifying(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Verify QR Ticket"
        description="Verify signed ticket tokens against live confirmed bookings in PostgreSQL."
      />

      <Card className="max-w-2xl p-6">
        <form noValidate onSubmit={handleSubmit} className="space-y-4">
          {errorMessage ? <Alert tone="error">{errorMessage}</Alert> : null}

          <Input
            label="QR ticket token"
            placeholder="Paste HMAC-signed ticket token..."
            required
            value={token}
            onChange={(e) => {
              setToken(e.target.value);
              setErrorMessage(null);
            }}
          />

          <Button
            type="submit"
            isLoading={isVerifying}
            loadingText="Verifying..."
            leftIcon={<QrCode className="h-4 w-4" aria-hidden="true" />}
          >
            Verify ticket
          </Button>
        </form>

        {result ? (
          <div
            className={`mt-6 rounded-xl border p-5 ${
              result.is_valid
                ? "border-green-200 bg-green-50 text-green-900"
                : "border-red-200 bg-red-50 text-red-900"
            }`}
          >
            <div className="flex items-start gap-3">
              {result.is_valid ? (
                <CheckCircle2 className="mt-0.5 h-6 w-6 shrink-0" aria-hidden="true" />
              ) : (
                <XCircle className="mt-0.5 h-6 w-6 shrink-0" aria-hidden="true" />
              )}
              <div className="space-y-2 text-sm">
                <p className="text-base font-bold">
                  {result.is_valid ? "Valid ticket" : "Ticket verification failed"}
                </p>
                {result.message ? <p>{result.message}</p> : null}

                {result.booking_reference ? (
                  <dl className="grid grid-cols-1 gap-2 pt-2 sm:grid-cols-2">
                    <div>
                      <dt className="text-xs opacity-75">Booking reference</dt>
                      <dd className="font-mono font-semibold">{result.booking_reference}</dd>
                    </div>
                    {result.event_name ? (
                      <div>
                        <dt className="text-xs opacity-75">Event</dt>
                        <dd className="font-semibold">{result.event_name}</dd>
                      </div>
                    ) : null}
                    {result.ticket_quantity !== null ? (
                      <div>
                        <dt className="text-xs opacity-75">Tickets</dt>
                        <dd className="font-semibold">{result.ticket_quantity}</dd>
                      </div>
                    ) : null}
                    {result.event_datetime ? (
                      <div>
                        <dt className="text-xs opacity-75">Schedule (IST)</dt>
                        <dd className="font-semibold">
                          {formatEventDateTime(result.event_datetime)}
                        </dd>
                      </div>
                    ) : null}
                  </dl>
                ) : null}
              </div>
            </div>
          </div>
        ) : null}
      </Card>
    </div>
  );
}
