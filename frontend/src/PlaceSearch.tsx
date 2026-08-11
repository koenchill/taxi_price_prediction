import { useEffect, useRef, useState } from "react";
import {
  autocomplete,
  details,
  type Place,
  type PlaceSuggestion,
} from "./api";

type Props = {
  label: string;
  tag: "A" | "B";
  placeholder: string;
  place: Place | null;
  onSelect: (place: Place) => void;
};

export default function PlaceSearch({
  label,
  tag,
  placeholder,
  place,
  onSelect,
}: Props) {
  const [query, setQuery] = useState("");
  const [suggestions, setSuggestions] = useState<PlaceSuggestion[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lockedLabel, setLockedLabel] = useState<string | null>(null);
  const requestId = useRef(0);

  useEffect(() => {
    const trimmed = query.trim();
    if (trimmed.length < 3) {
      setSuggestions([]);
      setError(null);
      setBusy(false);
      return;
    }

    if (lockedLabel && trimmed === lockedLabel.trim()) {
      setSuggestions([]);
      setBusy(false);
      return;
    }

    setBusy(true);
    setError(null);
    const currentId = ++requestId.current;
    const timer = window.setTimeout(async () => {
      try {
        const data = await autocomplete(trimmed);
        if (currentId !== requestId.current) return;
        const next = data.suggestions.slice(0, 6);
        setSuggestions(next);
        if (!next.length) setError("No matching places.");
      } catch (err) {
        if (currentId !== requestId.current) return;
        setSuggestions([]);
        setError(err instanceof Error ? err.message : "Search failed");
      } finally {
        if (currentId === requestId.current) setBusy(false);
      }
    }, 280);

    return () => window.clearTimeout(timer);
  }, [query, lockedLabel]);

  async function pick(item: PlaceSuggestion) {
    setBusy(true);
    setError(null);
    try {
      const selected = await details(item.place_id);
      onSelect(selected);
      setQuery(item.description);
      setLockedLabel(item.description);
      setSuggestions([]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load place");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="field">
      <label>{label}</label>
      <div className="search-row">
        <input
          value={query}
          onChange={(e) => {
            const value = e.target.value;
            setQuery(value);
            if (lockedLabel && value.trim() !== lockedLabel.trim()) {
              setLockedLabel(null);
            }
          }}
          placeholder={placeholder}
          autoComplete="off"
        />
        {busy && <span className="search-hint">Finding…</span>}
      </div>

      {!!suggestions.length && (
        <div className="suggestions">
          {suggestions.map((s) => (
            <button key={s.place_id} type="button" onClick={() => pick(s)}>
              {s.description}
            </button>
          ))}
        </div>
      )}

      {place && (
        <div className="chip">
          <span className="tag">{tag}</span>
          <span className="name">{place.name}</span>
          <span className="addr">{place.address}</span>
        </div>
      )}

      {error && <div className="error">{error}</div>}
    </div>
  );
}
