import React, { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { ArrowRight, FolderPlus, Search } from 'lucide-react';
import { contractorsApi, documentsApi, projectsApi, tenderApi } from '../../api';
import { useWorkspace } from '../../context/WorkspaceContext';
import {
  Card,
  EmptyState,
  ErrorBanner,
  LoadingState,
  ModalDialog,
  PageHeader,
  StatusBadge,
} from '../../components/ui/Primitives';
import { PROJECT_CATEGORIES, formatDateTime } from '../../utils/formatters';

export function ProjectsPage() {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const { refreshProjects } = useWorkspace();

  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const [search, setSearch] = useState('');
  const [typeFilter, setTypeFilter] = useState('all');
  const [categoryFilter, setCategoryFilter] = useState('all');

  const createOpen = searchParams.get('create') === '1';
  const [name, setName] = useState('');
  const [categoryChoice, setCategoryChoice] = useState('Hospitals');
  const [customCategory, setCustomCategory] = useState('');
  const [procurementType, setProcurementType] = useState('government');
  const [currency, setCurrency] = useState('INR');
  const [description, setDescription] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState(null);

  const loadList = async () => {
    setLoading(true);
    setError(null);
    try {
      const list = await refreshProjects();
      const enriched = await Promise.all(
        list.map(async (proj) => {
          const [docs, ctrs, hist, tender] = await Promise.all([
            documentsApi.list(proj.project_id).catch(() => []),
            contractorsApi.list(proj.project_id).catch(() => []),
            projectsApi.history(proj.project_id).catch(() => ({ evaluation_runs: [] })),
            tenderApi.getLatest(proj.project_id).catch(() => null),
          ]);
          return {
            ...proj,
            docCount: docs.length,
            contractorCount: ctrs.length,
            tenderRef: tender?.tender_summary?.tender_reference || null,
            workflowState: tender?.tender_summary?.review_status || 'setup',
            lastRun: hist?.evaluation_runs?.[0] || null,
          };
        })
      );
      setRows(enriched);
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadList();
  }, []);

  const filteredRows = useMemo(() => {
    const q = search.trim().toLowerCase();
    return rows.filter((r) => {
      if (typeFilter !== 'all' && r.procurement_type !== typeFilter) return false;
      if (categoryFilter !== 'all' && r.category !== categoryFilter) return false;
      if (
        q &&
        !r.name.toLowerCase().includes(q) &&
        !(r.tenderRef || '').toLowerCase().includes(q) &&
        !r.category.toLowerCase().includes(q)
      ) {
        return false;
      }
      return true;
    });
  }, [rows, search, typeFilter, categoryFilter]);

  const handleCreate = async (e) => {
    e.preventDefault();
    const effectiveCategory =
      categoryChoice === 'Custom' ? customCategory.trim() : categoryChoice;
    if (!name.trim() || !effectiveCategory) {
      setFormError('Project name and construction category are required.');
      return;
    }
    setSubmitting(true);
    setFormError(null);
    try {
      const created = await projectsApi.create({
        name: name.trim(),
        category: effectiveCategory,
        procurement_type: procurementType,
        currency: currency.trim() || 'INR',
        description: description.trim() || null,
      });
      await refreshProjects();
      setSearchParams({});
      navigate(`/projects/${created.project_id}`);
    } catch (err) {
      setFormError(err.message || 'Failed to create project.');
    } finally {
      setSubmitting(false);
    }
  };

  const uniqueCategories = Array.from(new Set(rows.map((r) => r.category)));

  return (
    <div>
      <PageHeader
        title="Tender Projects"
        subtitle="Manage government and private construction tender evaluations backed by PostgreSQL."
        actions={
          <button
            type="button"
            onClick={() => setSearchParams({ create: '1' })}
            className="focus-ring inline-flex items-center gap-1.5 rounded bg-[#2563EB] px-3.5 py-2 text-xs font-medium text-white hover:bg-blue-700"
          >
            <FolderPlus className="h-4 w-4" aria-hidden="true" />
            New Tender Project
          </button>
        }
      />

      {error && <ErrorBanner error={error} onRetry={loadList} />}

      <Card className="mb-4">
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
          <div className="relative">
            <Search
              className="pointer-events-none absolute top-2.5 left-2.5 h-4 w-4 text-[#64748B]"
              aria-hidden="true"
            />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search by project name, tender reference, or category..."
              aria-label="Search projects"
              className="focus-ring w-full rounded border border-[#E2E8F0] py-1.5 pr-3 pl-8 text-xs text-[#0F172A]"
            />
          </div>
          <select
            value={typeFilter}
            onChange={(e) => setTypeFilter(e.target.value)}
            aria-label="Filter by procurement type"
            className="focus-ring rounded border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs"
          >
            <option value="all">All Procurement Types</option>
            <option value="government">Government</option>
            <option value="private">Private</option>
          </select>
          <select
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            aria-label="Filter by category"
            className="focus-ring rounded border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs"
          >
            <option value="all">All Categories</option>
            {uniqueCategories.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
        </div>
      </Card>

      {loading ? (
        <LoadingState message="Loading project records..." />
      ) : filteredRows.length === 0 ? (
        <EmptyState
          title="No matching projects found"
          description={
            rows.length === 0
              ? 'Create your first tender project to begin uploading documents and extracting requirements.'
              : 'Adjust search or filter controls to locate an existing project.'
          }
          action={
            rows.length === 0 && (
              <button
                type="button"
                onClick={() => setSearchParams({ create: '1' })}
                className="focus-ring rounded bg-[#2563EB] px-3.5 py-2 text-xs font-medium text-white"
              >
                Create Project
              </button>
            )
          }
        />
      ) : (
        <Card bodyClassName="p-0">
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-[#E2E8F0] text-left text-xs">
              <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-[#64748B]">
                <tr>
                  <th className="px-4 py-2.5">Project</th>
                  <th className="px-4 py-2.5">Tender Ref</th>
                  <th className="px-4 py-2.5">Category</th>
                  <th className="px-4 py-2.5">Type</th>
                  <th className="px-4 py-2.5">Docs</th>
                  <th className="px-4 py-2.5">Contractors</th>
                  <th className="px-4 py-2.5">Criteria State</th>
                  <th className="px-4 py-2.5">Last Analysis</th>
                  <th className="px-4 py-2.5">Created</th>
                  <th className="px-4 py-2.5 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E2E8F0] bg-white">
                {filteredRows.map((row) => (
                  <tr key={row.project_id} className="hover:bg-slate-50">
                    <td className="px-4 py-2.5 font-medium text-[#0F172A]">
                      <Link to={`/projects/${row.project_id}`} className="hover:text-[#2563EB]">
                        {row.name}
                      </Link>
                    </td>
                    <td className="px-4 py-2.5 text-[#64748B]">{row.tenderRef || 'Unavailable'}</td>
                    <td className="px-4 py-2.5">{row.category}</td>
                    <td className="px-4 py-2.5 capitalize">{row.procurement_type}</td>
                    <td className="px-4 py-2.5 tabular-nums">{row.docCount}</td>
                    <td className="px-4 py-2.5 tabular-nums">{row.contractorCount} / 25</td>
                    <td className="px-4 py-2.5">
                      <StatusBadge status={row.workflowState} />
                    </td>
                    <td className="px-4 py-2.5">
                      {row.lastRun ? <StatusBadge status={row.lastRun.status} /> : 'None'}
                    </td>
                    <td className="px-4 py-2.5 text-[#64748B]">{formatDateTime(row.created_at)}</td>
                    <td className="px-4 py-2.5 text-right">
                      <Link
                        to={`/projects/${row.project_id}`}
                        className="focus-ring inline-flex items-center gap-1 rounded border border-[#E2E8F0] px-2.5 py-1 font-medium text-[#2563EB] hover:bg-blue-50"
                      >
                        Open
                        <ArrowRight className="h-3 w-3" aria-hidden="true" />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      <ModalDialog
        open={createOpen}
        title="Create Tender Evaluation Project"
        onClose={() => setSearchParams({})}
      >
        <form onSubmit={handleCreate} className="space-y-3 text-xs">
          {formError && <ErrorBanner error={formError} onDismiss={() => setFormError(null)} />}
          <div>
            <label htmlFor="proj-name" className="block font-medium text-[#0F172A]">
              Project Name *
            </label>
            <input
              id="proj-name"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g., SNMMCH Hospital Redevelopment Dhanbad (JSBCCL/65/2026-27)"
              className="focus-ring mt-1 w-full rounded border border-[#E2E8F0] px-3 py-2"
            />
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label htmlFor="proj-category" className="block font-medium text-[#0F172A]">
                Project Category *
              </label>
              <select
                id="proj-category"
                value={categoryChoice}
                onChange={(e) => setCategoryChoice(e.target.value)}
                className="focus-ring mt-1 w-full rounded border border-[#E2E8F0] bg-white px-3 py-2"
              >
                {PROJECT_CATEGORIES.map((cat) => (
                  <option key={cat} value={cat}>
                    {cat}
                  </option>
                ))}
                <option value="Custom">Custom Category...</option>
              </select>
            </div>
            <div>
              <label htmlFor="proj-type" className="block font-medium text-[#0F172A]">
                Procurement Type *
              </label>
              <select
                id="proj-type"
                value={procurementType}
                onChange={(e) => setProcurementType(e.target.value)}
                className="focus-ring mt-1 w-full rounded border border-[#E2E8F0] bg-white px-3 py-2"
              >
                <option value="government">Government</option>
                <option value="private">Private</option>
              </select>
            </div>
          </div>

          {categoryChoice === 'Custom' && (
            <div>
              <label htmlFor="proj-custom-cat" className="block font-medium text-[#0F172A]">
                Custom Category *
              </label>
              <input
                id="proj-custom-cat"
                required
                value={customCategory}
                onChange={(e) => setCustomCategory(e.target.value)}
                placeholder="Enter construction category"
                className="focus-ring mt-1 w-full rounded border border-[#E2E8F0] px-3 py-2"
              />
            </div>
          )}

          <div>
            <label htmlFor="proj-currency" className="block font-medium text-[#0F172A]">
              Currency
            </label>
            <input
              id="proj-currency"
              value={currency}
              onChange={(e) => setCurrency(e.target.value.toUpperCase())}
              className="focus-ring mt-1 w-32 rounded border border-[#E2E8F0] px-3 py-2 uppercase"
            />
          </div>

          <div>
            <label htmlFor="proj-desc" className="block font-medium text-[#0F172A]">
              Description
            </label>
            <textarea
              id="proj-desc"
              rows={3}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Optional scope or tender context..."
              className="focus-ring mt-1 w-full rounded border border-[#E2E8F0] px-3 py-2"
            />
          </div>

          <p className="text-[11px] text-[#64748B]">
            Category selection provides contextual metadata only; IntelliBid never hardcodes engineering rules from category names.
          </p>

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={() => setSearchParams({})}
              className="focus-ring rounded border border-[#E2E8F0] px-3 py-1.5 font-medium text-[#475569] hover:bg-slate-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="focus-ring rounded bg-[#2563EB] px-4 py-1.5 font-medium text-white hover:bg-blue-700 disabled:opacity-60"
            >
              {submitting ? 'Creating...' : 'Create Project'}
            </button>
          </div>
        </form>
      </ModalDialog>
    </div>
  );
}
