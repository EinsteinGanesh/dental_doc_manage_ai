"use client";

import { useCallback, useEffect, useState } from "react";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

interface SupplierItem {
  id: string;
  name: string;
  phone?: string | null;
  email?: string | null;
  notes?: string | null;
}

interface MedicineItem {
  id: string;
  medicine_name: string;
  category: string;
  unit: string;
  current_stock: number;
  reorder_level: number;
  supplier_id?: string | null;
  suppliers?: { id: string; name: string; phone?: string } | null;
}

interface RestockNotification {
  id: string;
  medicine_id: string;
  current_stock: number;
  reorder_level: number;
  message_en: string;
  message_ta: string;
  status: "open" | "ordered" | "resolved";
  medicine_inventory?: { medicine_name: string; unit: string } | null;
  suppliers?: { name: string; phone?: string } | null;
}

export default function InventoryPage() {
  const [medicines, setMedicines] = useState<MedicineItem[]>([]);
  const [notifications, setNotifications] = useState<RestockNotification[]>([]);
  const [suppliers, setSuppliers] = useState<SupplierItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Add new medicine form
  const [name, setName] = useState("");
  const [category, setCategory] = useState("antibiotic");
  const [unit, setUnit] = useState("tablets");
  const [initialStock, setInitialStock] = useState(50);
  const [reorderLevel] = useState(20);
  const [adding, setAdding] = useState(false);

  // Add supplier form
  const [supName, setSupName] = useState("");
  const [supPhone, setSupPhone] = useState("");
  const [supEmail, setSupEmail] = useState("");
  const [addingSup, setAddingSup] = useState(false);

  const loadInventory = useCallback(async () => {
    try {
      setError(null);
      const [invRes, supRes] = await Promise.all([
        fetch(`${API_BASE}/api/v1/inventory`, { cache: "no-store" }),
        fetch(`${API_BASE}/api/v1/suppliers`, { cache: "no-store" }),
      ]);
      if (!invRes.ok) throw new Error(`API error ${invRes.status}`);
      const invData = await invRes.json();
      setMedicines(invData.medicines || []);
      setNotifications(invData.notifications || []);

      if (supRes.ok) {
        const supData = await supRes.json();
        setSuppliers(supData.suppliers || []);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load inventory");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadInventory();
  }, [loadInventory]);

  async function handleAdjustStock(medicineId: string, delta: number) {
    try {
      setError(null);
      const res = await fetch(`${API_BASE}/api/v1/inventory/${medicineId}/adjust`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ delta }),
      });
      if (!res.ok) throw new Error(`Failed (${res.status})`);
      await loadInventory();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Stock update failed");
    }
  }

  async function handleLinkSupplier(medicineId: string, supplierId: string) {
    try {
      setError(null);
      const res = await fetch(`${API_BASE}/api/v1/inventory/${medicineId}/supplier`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ supplier_id: supplierId || null }),
      });
      if (!res.ok) throw new Error(`Failed (${res.status})`);
      await loadInventory();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to link supplier");
    }
  }

  async function handleMarkOrdered(notificationId: string) {
    try {
      setError(null);
      const res = await fetch(`${API_BASE}/api/v1/inventory/notifications/${notificationId}/order`, {
        method: "POST",
      });
      if (!res.ok) throw new Error(`Failed (${res.status})`);
      await loadInventory();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update notification");
    }
  }

  async function handleAddMedicine(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim()) return;
    setAdding(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/api/v1/inventory`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          medicine_name: name.trim(),
          category,
          unit,
          current_stock: initialStock,
          reorder_level: reorderLevel,
        }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || `Failed (${res.status})`);
      }
      setName("");
      await loadInventory();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add medicine");
    } finally {
      setAdding(false);
    }
  }

  async function handleAddSupplier(e: React.FormEvent) {
    e.preventDefault();
    if (!supName.trim()) return;
    setAddingSup(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/api/v1/suppliers`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: supName.trim(),
          phone: supPhone.trim() || null,
          email: supEmail.trim() || null,
        }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || `Failed (${res.status})`);
      }
      setSupName("");
      setSupPhone("");
      setSupEmail("");
      await loadInventory();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add supplier");
    } finally {
      setAddingSup(false);
    }
  }

  const lowStockCount = medicines.filter((m) => m.current_stock <= m.reorder_level).length;

  return (
    <main className="min-h-screen bg-slate-100 p-4 md:p-6">
      <div className="mx-auto max-w-6xl space-y-5">
        {/* Header */}
        <header className="flex flex-wrap items-center justify-between gap-4 rounded-2xl bg-white p-5 shadow-sm border border-slate-200">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">
              💊 மருந்து இருப்பு — Medicine Stock &amp; Suppliers
            </h1>
            <p className="text-sm text-slate-500 mt-1">
              Medicines: {medicines.length} • Suppliers: {suppliers.length} • Low Stock Alerts:{" "}
              <span className={lowStockCount > 0 ? "font-bold text-rose-600" : "font-semibold text-emerald-700"}>
                {lowStockCount}
              </span>
            </p>
          </div>
          <button
            onClick={loadInventory}
            className="rounded-xl bg-slate-900 px-5 py-2.5 text-sm font-semibold text-white hover:bg-slate-800"
          >
            🔄 புதுப்பி / Refresh
          </button>
        </header>

        {error && (
          <div className="rounded-xl border border-rose-300 bg-rose-50 p-4 text-rose-800 text-sm font-medium">
            ⚠️ {error}
          </div>
        )}

        {/* Low-Stock & Supplier Restock Notifications */}
        {notifications.length > 0 && (
          <section className="rounded-2xl border border-rose-300 bg-rose-50 p-5 space-y-3">
            <h2 className="text-base font-bold text-rose-900">
              🔔 Low-Stock &amp; Supplier Restock Notifications ({notifications.length})
            </h2>
            <div className="space-y-2">
              {notifications.map((n) => {
                const phoneDigits = (n.suppliers?.phone || "").replace(/\D/g, "");
                const medLabel = n.medicine_inventory?.medicine_name || "Medicine";
                const unitLabel = n.medicine_inventory?.unit || "units";
                const waText = encodeURIComponent(
                  `Hello ${n.suppliers?.name || "Supplier"}, please restock ${medLabel} for our Dental Hospital (Current stock: ${n.current_stock} ${unitLabel}).`
                );

                return (
                  <div
                    key={n.id}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-xl bg-white p-3.5 border border-rose-200"
                  >
                    <div>
                      <p className="text-sm font-bold text-rose-900">{n.message_en}</p>
                      <p className="text-xs text-slate-700 mt-0.5">{n.message_ta}</p>
                      <p className="text-xs text-slate-500 mt-1">
                        Supplier:{" "}
                        {n.suppliers?.name
                          ? `${n.suppliers.name} (${n.suppliers.phone || "No phone"})`
                          : "Not linked yet — select one in the table below"}
                      </p>
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      {phoneDigits && (
                        <a
                          href={`https://wa.me/${phoneDigits}?text=${waText}`}
                          target="_blank"
                          rel="noreferrer"
                          className="rounded-lg bg-emerald-600 px-3.5 py-2 text-xs font-bold text-white hover:bg-emerald-700"
                        >
                          📲 WhatsApp Supplier
                        </a>
                      )}
                      {n.status === "open" ? (
                        <button
                          onClick={() => handleMarkOrdered(n.id)}
                          className="rounded-lg bg-rose-600 px-4 py-2 text-xs font-bold text-white hover:bg-rose-700"
                        >
                          📦 Mark Restock Ordered
                        </button>
                      ) : (
                        <span className="rounded-lg bg-amber-100 border border-amber-300 px-3 py-1.5 text-xs font-bold text-amber-900">
                          🚚 Ordered from Supplier
                        </span>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </section>
        )}

        {/* Medicine Stock Table */}
        <section className="rounded-2xl bg-white shadow-sm border border-slate-200 overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3">Medicine Name</th>
                  <th className="px-4 py-3">Stock</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Supplier</th>
                  <th className="px-4 py-3 text-right">Quick Adjust</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {loading ? (
                  <tr>
                    <td colSpan={5} className="px-4 py-8 text-center text-slate-500">
                      Loading medicine inventory...
                    </td>
                  </tr>
                ) : (
                  medicines.map((m) => {
                    const isLow = m.current_stock <= m.reorder_level;
                    return (
                      <tr key={m.id} className={isLow ? "bg-rose-50/40" : ""}>
                        <td className="px-4 py-3">
                          <div className="font-semibold text-slate-900">{m.medicine_name}</div>
                          <div className="text-xs text-slate-500 capitalize">
                            {m.category} • Reorder at {m.reorder_level}
                          </div>
                        </td>
                        <td className="px-4 py-3 font-bold text-slate-900">
                          {m.current_stock} <span className="font-normal text-slate-500">{m.unit}</span>
                        </td>
                        <td className="px-4 py-3">
                          {isLow ? (
                            <span className="rounded-full bg-rose-100 border border-rose-300 px-2.5 py-0.5 text-xs font-bold text-rose-800">
                              🚨 LOW STOCK
                            </span>
                          ) : (
                            <span className="rounded-full bg-emerald-100 border border-emerald-300 px-2.5 py-0.5 text-xs font-bold text-emerald-800">
                              ✅ IN STOCK
                            </span>
                          )}
                        </td>
                        <td className="px-4 py-3">
                          <select
                            value={m.supplier_id || ""}
                            onChange={(e) => handleLinkSupplier(m.id, e.target.value)}
                            className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                          >
                            <option value="">-- Assign Supplier --</option>
                            {suppliers.map((s) => (
                              <option key={s.id} value={s.id}>
                                {s.name}
                              </option>
                            ))}
                          </select>
                        </td>
                        <td className="px-4 py-3 text-right space-x-1.5 whitespace-nowrap">
                          <button
                            onClick={() => handleAdjustStock(m.id, -5)}
                            className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-semibold hover:bg-slate-100"
                          >
                            -5
                          </button>
                          <button
                            onClick={() => handleAdjustStock(m.id, -1)}
                            className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-semibold hover:bg-slate-100"
                          >
                            -1
                          </button>
                          <button
                            onClick={() => handleAdjustStock(m.id, 20)}
                            className="rounded-lg bg-emerald-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-emerald-700"
                          >
                            +20 Restock
                          </button>
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </section>

        {/* Add Medicine & Add Supplier Forms */}
        <div className="grid gap-5 lg:grid-cols-2">
          <section className="rounded-2xl bg-white p-5 shadow-sm border border-slate-200">
            <h2 className="text-base font-bold text-slate-900 mb-3">➕ Add New Medicine</h2>
            <form onSubmit={handleAddMedicine} className="grid gap-3 sm:grid-cols-2">
              <input
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Medicine name (e.g. Metronidazole 400mg)"
                className="sm:col-span-2 rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
              <select
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                className="rounded-xl border border-slate-300 px-3 py-2 text-sm bg-white"
              >
                <option value="antibiotic">Antibiotic</option>
                <option value="analgesic">Analgesic / Painkiller</option>
                <option value="anesthetic">Anesthetic</option>
                <option value="antiseptic">Antiseptic</option>
                <option value="consumable">Consumable</option>
              </select>
              <input
                value={unit}
                onChange={(e) => setUnit(e.target.value)}
                placeholder="Unit (tablets/vials)"
                className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
              <input
                type="number"
                min={0}
                value={initialStock}
                onChange={(e) => setInitialStock(Number(e.target.value))}
                placeholder="Initial Stock"
                className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
              <button
                type="submit"
                disabled={adding}
                className="rounded-xl bg-slate-900 px-4 py-2 text-sm font-bold text-white hover:bg-slate-800 disabled:opacity-50"
              >
                {adding ? "Adding..." : "Add Medicine"}
              </button>
            </form>
          </section>

          <section className="rounded-2xl bg-white p-5 shadow-sm border border-slate-200 space-y-3">
            <h2 className="text-base font-bold text-slate-900">🚚 Add Medicine Supplier</h2>
            <form onSubmit={handleAddSupplier} className="grid gap-3 sm:grid-cols-2">
              <input
                required
                value={supName}
                onChange={(e) => setSupName(e.target.value)}
                placeholder="Supplier Name (e.g. Sri Murugan Pharma)"
                className="sm:col-span-2 rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
              <input
                value={supPhone}
                onChange={(e) => setSupPhone(e.target.value)}
                placeholder="WhatsApp / Phone (+91...)"
                className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
              <input
                value={supEmail}
                onChange={(e) => setSupEmail(e.target.value)}
                placeholder="Email (optional)"
                className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
              <button
                type="submit"
                disabled={addingSup}
                className="sm:col-span-2 rounded-xl bg-emerald-600 px-4 py-2 text-sm font-bold text-white hover:bg-emerald-700 disabled:opacity-50"
              >
                {addingSup ? "Saving..." : "Save Supplier"}
              </button>
            </form>
          </section>
        </div>
      </div>
    </main>
  );
}
