"use client";

import { Sources } from "./sources";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { RefreshCw, Lock } from "lucide-react";

import {
  Button,
  Card,
  DataTable,
  EmptyState,
  ErrorState,
  LoadingSkeleton,
  MetricCard,
  PageHeader,
  Select,
} from "@/components/ui/primitives";

import { get } from "@/lib/api/client";
import { message } from "../monitoring/read";
import { utc } from "../overview/model";

import {
  summarizeSpaces,
  polygonPoints,
  regionBounds,
} from "./model";

import "./settings.css";

function CameraSettings({ id }: { id: string }) {
  const camera = useQuery({
    queryKey: ["settings-camera", id],
    queryFn: ({ signal }) =>
      get("/api/v1/cameras/{id}", { id, signal }),
  });

  const spaces = useQuery({
    queryKey: ["settings-spaces", id],
    queryFn: ({ signal }) =>
      get("/api/v1/cameras/{id}/spaces", { id, signal }),
  });

  const status = useQuery({
    queryKey: ["settings-status", id],
    refetchInterval: 3000,
    queryFn: ({ signal }) =>
      get("/api/v1/cameras/{id}/status", { id, signal }),
  });

  const [selected, setSelected] = useState<string | null>(null);

  const loading =
    camera.isPending ||
    spaces.isPending ||
    status.isPending;

  const error =
    camera.error ||
    spaces.error ||
    status.error;

  const fetching =
    camera.isFetching ||
    spaces.isFetching ||
    status.isFetching;

  function refresh() {
    void camera.refetch();
    void spaces.refetch();
    void status.refetch();
  }

  if (loading) return <LoadingSkeleton />;

  if (error) {
    return (
      <ErrorState title={message(error)}>
        <Button onClick={refresh}>Retry</Button>
      </ErrorState>
    );
  }

  const c = camera.data;
  const s = status.data;
  const regions = spaces.data ?? [];
  const stats = summarizeSpaces(regions);

  if (!c || !s) {
    return <EmptyState title="Configuration unavailable" />;
  }

  if (
    c.id !== id ||
    s.camera_id !== id ||
    regions.some(region => region.camera_id !== id)
  ) {
    return (
      <ErrorState title="Camera configuration mismatch">
        <Button onClick={refresh}>Retry</Button>
      </ErrorState>
    );
  }

  return (
    <>
      <div className="settings-actions">
        <span className="settings-readonly">
          <Lock size={15} />
          Saved configuration · read only
        </span>

        <Button disabled={fetching} onClick={refresh}>
          <RefreshCw size={16} />
          Refresh
        </Button>
      </div>

      <section
        className="settings-metrics"
        aria-label="Parking configuration metrics"
      >
        <MetricCard
          label="Total Spaces"
          value={stats.total}
        />

        <MetricCard
          label="Active Spaces"
          value={stats.active}
        />

        <MetricCard
          label="Inactive Spaces"
          value={stats.inactive}
        />
      </section>

      <div className="settings-grid">
        <Card className="settings-config">
          <h2>Camera configuration</h2>

          <dl>
            <dt>Camera ID</dt>
            <dd>{c.id}</dd>

            <dt>Camera name</dt>
            <dd>{c.name}</dd>

            <dt>Configuration</dt>
            <dd>
              <span
                className="settings-state"
                data-active={c.enabled}
              >
                {c.enabled ? "Enabled" : "Disabled"}
              </span>
            </dd>

            <dt>Created at</dt>
            <dd>{utc(c.created_at)}</dd>

            <dt>Camera status (reported)</dt>
            <dd>{s.camera_status ?? "Unknown"}</dd>

            <dt>Worker status (reported)</dt>
            <dd>{s.worker_status ?? "Unknown"}</dd>

            <dt>Last heartbeat</dt>
            <dd>
              {s.last_heartbeat
                ? utc(s.last_heartbeat)
                : "Unavailable"}
            </dd>

            <dt>Heartbeat freshness</dt>
            <dd>
              {s.heartbeat_stale == null
                ? "Unknown"
                : s.heartbeat_stale
                  ? "Stale"
                  : "Fresh at last check"}
            </dd>

            <dt>Pipeline version</dt>
            <dd>{s.pipeline_version ?? "Unavailable"}</dd>
          </dl>

          {s.last_error && (
            <p role="alert">
              Worker reported an error.
            </p>
          )}
        </Card>

        <Card className="settings-regions">
          <h2>Parking regions</h2>

          <p>
            Configured regions of interest (ROI).
          </p>

          {regions.length === 0 ? (
            <p>No parking regions configured.</p>
          ) : (
            <div className="settings-stage">
              <svg
                viewBox={regionBounds(regions)}
                role="img"
                aria-label="Configured parking regions"
              >
                {regions.map(region => (
                  <polygon
                    key={region.roi_id}
                    points={polygonPoints(region)}
                    className="settings-roi"
                    data-active={region.active}
                    data-selected={
                      selected === region.roi_id
                    }
                    onClick={() =>
                      setSelected(region.roi_id)
                    }
                  >
                    <title>
                      {region.roi_id}
                      {" - "}
                      {region.active ? "Active" : "Inactive"}
                    </title>
                  </polygon>
                ))}
              </svg>
            </div>
          )}

          <div className="settings-legend">
            <span>
              <i data-active="true" />
              Active region
            </span>

            <span>
              <i data-active="false" />
              Inactive region
            </span>
          </div>

          {selected && regions.some(r => r.roi_id === selected) && (
            <p>Selected region: {selected}</p>
          )}
        </Card>
      </div>

      <Card className="settings-table">
        <h2>Configured parking spaces</h2>

        {regions.length === 0 ? (
          <p>No parking spaces configured.</p>
        ) : (
          <DataTable title="Configured parking spaces">
            <thead>
              <tr>
                <th>Space ID</th>
                <th>Configuration</th>
                <th>Polygon vertices</th>
                <th>Region</th>
              </tr>
            </thead>

            <tbody>
              {regions.map(region => (
                <tr key={region.roi_id}>
                  <th scope="row">{region.roi_id}</th>

                  <td>
                    <span
                      className="settings-state"
                      data-active={region.active}
                    >
                      {region.active ? "Active" : "Inactive"}
                    </span>
                  </td>

                  <td>{region.polygon.length}</td>

                  <td>
                    <Button
                      aria-pressed={selected === region.roi_id}
                      onClick={() =>
                        setSelected(region.roi_id)
                      }
                    >
                      View region
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </DataTable>
        )}
      </Card>
    </>
  );
}

export function Settings() {
  const [selectedId, setSelectedId] = useState("");

  const cameras = useQuery({
    queryKey: ["settings-cameras"],
    queryFn: ({ signal }) =>
      get("/api/v1/cameras", { signal }),
  });

  const list = cameras.data ?? [];

  const current =
    list.find(camera => camera.id === selectedId) ??
    list[0];

  return (
    <div className="settings">
      <PageHeader title="Parking Settings">
        <p>
          Review camera configurations and parking regions.
        </p>

        {list.length > 0 && (
          <Select
            label="Camera"
            value={current?.id ?? ""}
            onChange={event =>
              setSelectedId(event.target.value)
            }
          >
            {list.map(camera => (
              <option key={camera.id} value={camera.id}>
                {camera.name} ({camera.id})
                {camera.enabled ? "" : " - Disabled"}
              </option>
            ))}
          </Select>
        )}
      </PageHeader>
      <Sources />

      {cameras.isPending ? (
        <LoadingSkeleton />
      ) : cameras.isError ? (
        <ErrorState title={message(cameras.error)}>
          <Button onClick={() => void cameras.refetch()}>
            Retry
          </Button>
        </ErrorState>
      ) : !current ? (
        <EmptyState title="No cameras configured">
          No parking configuration is available.
        </EmptyState>
      ) : (
        <CameraSettings
          key={current.id}
          id={current.id}
        />
      )}
    </div>
  );
}