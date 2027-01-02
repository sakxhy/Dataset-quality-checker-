import { useEffect, useState } from "react";
import type { SemanticSuggestion } from "../types";

interface SemanticSuggestionsProps {
  suggestions: SemanticSuggestion[];
  confirmedSemantics: Record<string, string>;
  activeDomain: string | null;
  saving: boolean;
  onConfirm: (confirmed: Record<string, string>, domain: string | null) => void;
}

export default function SemanticSuggestions({
  suggestions,
  confirmedSemantics,
  activeDomain,
  saving,
  onConfirm,
}: SemanticSuggestionsProps) {
  const safeSuggestions = Array.isArray(suggestions) ? suggestions : [];
  const [draft, setDraft] = useState<Record<string, string>>({});
  const [selectedDomain, setSelectedDomain] = useState<string>(activeDomain || "");

  useEffect(() => {
    const initial: Record<string, string> = { ...confirmedSemantics };
    for (const item of safeSuggestions) {
      if (!initial[item.column] && item.suggested_type) {
        initial[item.column] = item.suggested_type;
      }
    }
    setDraft(initial);
  }, [suggestions, confirmedSemantics]);

  useEffect(() => {
    setSelectedDomain(activeDomain || "");
  }, [activeDomain]);

  function handleSave() {
    onConfirm(draft, selectedDomain || null);
  }

  return (
    <section className="card">
      <h2>Semantic Suggestions &amp; Confirmation</h2>
      <p className="card-subtitle">
        Confirm or adjust detected column meanings before applying domain-specific rules.
      </p>

      {safeSuggestions.length > 0 ? (
        <>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Column</th>
                  <th>Suggested Meaning</th>
                  <th>Confidence</th>
                  <th>Status</th>
                  <th>Confirm / Override</th>
                  <th>Reason</th>
                </tr>
              </thead>
              <tbody>
                {safeSuggestions.map((item) => (
                  <tr key={item.column}>
                    <td>
                      <strong>{item.column}</strong>
                    </td>
                    <td>{item.suggested_type || "-"}</td>
                    <td>
                      {typeof item.confidence === "number"
                        ? `${(item.confidence * 100).toFixed(0)}%`
                        : "-"}
                    </td>
                    <td>
                      <span
                        className={`badge ${
                          item.status === "confirmed"
                            ? "confirmed"
                            : item.needs_confirmation
                              ? "uncertain"
                              : "suggested"
                        }`}
                      >
                        {item.status || (item.needs_confirmation ? "Needs review" : "Suggested")}
                      </span>
                    </td>
                    <td>
                      <input
                        type="text"
                        value={draft[item.column] || ""}
                        placeholder="e.g. unit_price"
                        onChange={(e) =>
                          setDraft((prev) => ({
                            ...prev,
                            [item.column]: e.target.value,
                          }))
                        }
                        style={{
                          padding: "0.35rem 0.5rem",
                          border: "1px solid #cbd5e1",
                          borderRadius: 6,
                          width: 160,
                        }}
                      />
                    </td>
                    <td>{item.reason || "-"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div
            className="upload-row"
            style={{ marginTop: "1rem", alignItems: "center" }}
          >
            <div className="field" style={{ maxWidth: 260 }}>
              <label htmlFor="confirm-domain">Apply Domain Rules</label>
              <select
                id="confirm-domain"
                value={selectedDomain}
                onChange={(e) => setSelectedDomain(e.target.value)}
              >
                <option value="">None (universal only)</option>
                <option value="retail">Retail domain profile</option>
              </select>
            </div>
            <button className="btn" type="button" onClick={handleSave} disabled={saving}>
              {saving ? "Saving..." : "Confirm & Apply"}
            </button>
          </div>
        </>
      ) : (
        <p className="empty-state">No semantic suggestions returned for this dataset.</p>
      )}
    </section>
  );
}
