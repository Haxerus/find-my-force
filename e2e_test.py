#!/usr/bin/env python3
"""
Find My Force - End-to-End Test & Load Test

Simulates the full participant experience:
  1. Health check
  2. Fetch receiver positions and path loss config
  3. Connect to observation feed (polling)
  4. Classify observations using a naive approach
  5. Submit classifications with geolocation estimates
  6. Check scores

Usage:
  # Single team E2E test (requires running server + admin key)
  python e2e_test.py --url http://localhost:8000 --admin-key <KEY>

  # Load test with 11 concurrent teams
  python e2e_test.py --url http://localhost:8000 --admin-key <KEY> --load-test

  # Custom parameters
  python e2e_test.py --url http://localhost:8000 --admin-key <KEY> --load-test --teams 5 --duration 60
"""

import argparse
import json
import math
import random
import statistics
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field

import requests

# Known friendly signal types from training data
FRIENDLY_LABELS = ["Radar-Altimeter", "Satcom", "short-range"]
# Possible hostile labels a team might guess
HOSTILE_LABELS = ["Airborne-detection", "Airborne-range", "Air-Ground-MTI", "EW-Jammer"]
ALL_LABELS = FRIENDLY_LABELS + HOSTILE_LABELS + ["AM radio", "UNKNOWN"]


@dataclass
class TeamStats:
    team_name: str = ""
    team_id: str = ""
    api_key: str = ""
    observations_received: int = 0
    submissions_made: int = 0
    submissions_accepted: int = 0
    submissions_rejected: int = 0
    poll_latencies_ms: list = field(default_factory=list)
    submit_latencies_ms: list = field(default_factory=list)
    errors: list = field(default_factory=list)
    final_score: dict = field(default_factory=dict)


def timed_request(method, url, **kwargs):
    """Make a request and return (response, latency_ms)."""
    start = time.time()
    resp = method(url, **kwargs)
    latency_ms = (time.time() - start) * 1000
    return resp, latency_ms


def naive_classify(iq_snapshot, snr_db):
    """
    Naive classifier for testing. Uses simple heuristics on IQ data.
    A real team would use ML - this just validates the pipeline works.
    """
    if not iq_snapshot or len(iq_snapshot) < 256:
        return random.choice(ALL_LABELS), 0.3

    i_data = iq_snapshot[:128]
    q_data = iq_snapshot[128:]

    # Compute simple features
    i_mean = sum(i_data) / len(i_data)
    q_mean = sum(q_data) / len(q_data)
    i_var = sum((x - i_mean) ** 2 for x in i_data) / len(i_data)
    q_var = sum((x - q_mean) ** 2 for x in q_data) / len(q_data)
    total_energy = sum(x ** 2 for x in iq_snapshot)
    peak_i = max(abs(x) for x in i_data)

    # Very simple heuristic classification
    if i_var > 0.5 and q_var > 0.5:
        label = "Radar-Altimeter"
        conf = 0.6
    elif total_energy < 5.0:
        label = "short-range"
        conf = 0.5
    elif peak_i > 2.0:
        label = "Satcom"
        conf = 0.55
    elif snr_db < 5.0:
        label = "UNKNOWN"
        conf = 0.3
    else:
        label = random.choice(ALL_LABELS)
        conf = 0.4

    return label, min(conf, 1.0)


def estimate_position(rssi_dbm, receiver_lat, receiver_lon, pathloss):
    """
    Naive geolocation: estimate emitter is some distance from receiver
    based on RSSI and path loss model. Returns a noisy position estimate.
    """
    rssi_ref = pathloss["rssi_ref_dbm"]
    d_ref = pathloss["d_ref_m"]
    n = pathloss["path_loss_exponent"]

    # Distance from path loss model
    if n == 0:
        dist_m = d_ref
    else:
        exponent = (rssi_ref - rssi_dbm) / (10 * n)
        dist_m = d_ref * (10 ** exponent)

    # Cap at reasonable distance
    dist_m = min(dist_m, 5000)

    # Convert to approximate lat/lon offset (1 degree lat ~ 111km)
    bearing = random.uniform(0, 2 * math.pi)
    dlat = (dist_m / 111000) * math.cos(bearing)
    dlon = (dist_m / (111000 * math.cos(math.radians(receiver_lat)))) * math.sin(bearing)

    # Add noise
    dlat += random.gauss(0, 0.0005)
    dlon += random.gauss(0, 0.0005)

    return receiver_lat + dlat, receiver_lon + dlon


def run_single_team(
    base_url: str,
    admin_key: str,
    team_name: str,
    duration_s: float,
    poll_interval_s: float = 2.0,
    verbose: bool = True,
) -> TeamStats:
    """Run a full E2E simulation for one team."""
    stats = TeamStats(team_name=team_name)
    headers_admin = {"X-API-Key": admin_key, "Content-Type": "application/json"}

    def log(msg):
        if verbose:
            print(f"  [{team_name}] {msg}")

    # --- Step 1: Register team ---
    try:
        resp, lat = timed_request(
            requests.post,
            f"{base_url}/admin/teams",
            headers=headers_admin,
            json={"team_name": team_name},
        )
        if resp.status_code != 200:
            stats.errors.append(f"Register failed: {resp.status_code} {resp.text}")
            return stats
        data = resp.json()
        stats.team_id = data["team_id"]
        stats.api_key = data["api_key"]
        log(f"Registered (id={stats.team_id}, {lat:.0f}ms)")
    except Exception as e:
        stats.errors.append(f"Register exception: {e}")
        return stats

    headers_team = {"X-API-Key": stats.api_key, "Content-Type": "application/json"}

    # --- Step 2: Health check ---
    try:
        resp, lat = timed_request(requests.get, f"{base_url}/health")
        log(f"Health: {resp.json().get('simulation_state', '?')} ({lat:.0f}ms)")
    except Exception as e:
        stats.errors.append(f"Health check: {e}")

    # --- Step 3: Fetch config (receivers + pathloss) ---
    receivers = []
    pathloss = {}
    try:
        resp, lat = timed_request(
            requests.get, f"{base_url}/config/receivers", headers=headers_team
        )
        receivers = resp.json().get("receivers", [])
        log(f"Got {len(receivers)} receivers ({lat:.0f}ms)")
    except Exception as e:
        stats.errors.append(f"Config receivers: {e}")

    try:
        resp, lat = timed_request(
            requests.get, f"{base_url}/config/pathloss", headers=headers_team
        )
        pathloss = resp.json()
        log(f"Got pathloss config ({lat:.0f}ms)")
    except Exception as e:
        stats.errors.append(f"Config pathloss: {e}")

    # Build receiver lookup
    rx_positions = {r["receiver_id"]: r for r in receivers}

    # --- Step 4: Poll observations, classify, and submit ---
    last_timestamp = None
    start_time = time.time()
    poll_count = 0

    while time.time() - start_time < duration_s:
        try:
            params = {"limit": 50}
            if last_timestamp:
                params["since"] = last_timestamp

            resp, lat = timed_request(
                requests.get,
                f"{base_url}/feed/observations",
                headers=headers_team,
                params=params,
            )
            stats.poll_latencies_ms.append(lat)
            poll_count += 1

            if resp.status_code == 429:
                log("Rate limited on poll, backing off...")
                time.sleep(5)
                continue

            if resp.status_code != 200:
                stats.errors.append(f"Poll error: {resp.status_code}")
                time.sleep(poll_interval_s)
                continue

            data = resp.json()
            observations = data.get("observations", [])
            stats.observations_received += len(observations)

            if observations:
                last_timestamp = observations[-1]["timestamp"]

            # Classify and submit each observation
            batch = []
            for obs in observations:
                label, confidence = naive_classify(
                    obs.get("iq_snapshot", []),
                    obs.get("snr_estimate_db", 10),
                )

                submission = {
                    "observation_id": obs["observation_id"],
                    "classification_label": label,
                    "confidence": confidence,
                }

                # Try geolocation if we have receiver info
                rx_id = obs.get("receiver_id")
                if rx_id in rx_positions and pathloss:
                    rx = rx_positions[rx_id]
                    est_lat, est_lon = estimate_position(
                        obs.get("rssi_dbm", -70),
                        rx["latitude"],
                        rx["longitude"],
                        pathloss,
                    )
                    submission["estimated_latitude"] = round(est_lat, 6)
                    submission["estimated_longitude"] = round(est_lon, 6)

                batch.append(submission)

            # Submit as batch if we have observations
            if batch:
                try:
                    resp, lat = timed_request(
                        requests.post,
                        f"{base_url}/submissions/batch",
                        headers=headers_team,
                        json={"submissions": batch},
                    )
                    stats.submit_latencies_ms.append(lat)

                    if resp.status_code == 429:
                        log("Rate limited on submit, backing off...")
                        time.sleep(5)
                        continue

                    if resp.status_code == 200:
                        result = resp.json()
                        stats.submissions_accepted += result.get("accepted_count", 0)
                        stats.submissions_rejected += result.get("rejected_count", 0)
                        stats.submissions_made += len(batch)
                    else:
                        stats.errors.append(f"Submit error: {resp.status_code} {resp.text[:100]}")
                except Exception as e:
                    stats.errors.append(f"Submit exception: {e}")

            if poll_count % 10 == 0:
                log(f"Poll #{poll_count}: {stats.observations_received} obs, {stats.submissions_made} subs")

        except Exception as e:
            stats.errors.append(f"Poll loop exception: {e}")

        time.sleep(poll_interval_s)

    # --- Step 5: Check scores ---
    try:
        resp, lat = timed_request(
            requests.get, f"{base_url}/scores/me", headers=headers_team
        )
        if resp.status_code == 200:
            stats.final_score = resp.json()
            log(f"Final score: {stats.final_score.get('total_score', 0):.1f} ({lat:.0f}ms)")
    except Exception as e:
        stats.errors.append(f"Scores check: {e}")

    return stats


def print_team_report(stats: TeamStats):
    """Print a summary report for one team."""
    print(f"\n--- {stats.team_name} (id={stats.team_id}) ---")
    print(f"  Observations received: {stats.observations_received}")
    print(f"  Submissions: {stats.submissions_made} (accepted={stats.submissions_accepted}, rejected={stats.submissions_rejected})")

    if stats.poll_latencies_ms:
        print(f"  Poll latency: median={statistics.median(stats.poll_latencies_ms):.0f}ms, "
              f"p95={sorted(stats.poll_latencies_ms)[int(len(stats.poll_latencies_ms)*0.95)]:.0f}ms, "
              f"max={max(stats.poll_latencies_ms):.0f}ms")

    if stats.submit_latencies_ms:
        print(f"  Submit latency: median={statistics.median(stats.submit_latencies_ms):.0f}ms, "
              f"p95={sorted(stats.submit_latencies_ms)[int(len(stats.submit_latencies_ms)*0.95)]:.0f}ms, "
              f"max={max(stats.submit_latencies_ms):.0f}ms")

    if stats.final_score:
        s = stats.final_score
        print(f"  Score: total={s.get('total_score', 0):.1f}, "
              f"classification={s.get('classification_score', 0):.1f}, "
              f"geolocation={s.get('geolocation_score', 0):.1f}, "
              f"novelty={s.get('novelty_detection_score', 0):.1f}")
        print(f"  Correct classifications: {s.get('correct_classifications', 0)}/{stats.submissions_accepted}")
        if s.get("average_cep_meters") is not None:
            print(f"  Average CEP: {s['average_cep_meters']:.1f}m")
        if s.get("per_class_scores"):
            print("  Per-class F1:")
            for cls in s["per_class_scores"]:
                print(f"    {cls['label']}: F1={cls['f1']:.3f} (n={cls['count']})")

    if stats.errors:
        print(f"  Errors ({len(stats.errors)}):")
        for err in stats.errors[:5]:
            print(f"    - {err}")
        if len(stats.errors) > 5:
            print(f"    ... and {len(stats.errors) - 5} more")


def run_e2e(base_url, admin_key, duration_s, verbose=True):
    """Run a single team E2E test."""
    print(f"\n{'='*60}")
    print(f"Find My Force - E2E Test (single team)")
    print(f"Server: {base_url}")
    print(f"Duration: {duration_s}s")
    print(f"{'='*60}")

    # Check server health first
    try:
        resp = requests.get(f"{base_url}/health", timeout=5)
        health = resp.json()
        print(f"Server status: {health.get('simulation_state', '?')}")
    except Exception as e:
        print(f"ERROR: Cannot reach server at {base_url}: {e}")
        sys.exit(1)

    # Start simulation if not running
    if health.get("simulation_state") != "running":
        print("Starting simulation...")
        resp = requests.post(
            f"{base_url}/admin/simulation/start",
            headers={"X-API-Key": admin_key},
        )
        if resp.status_code != 200:
            print(f"WARNING: Could not start simulation: {resp.status_code} {resp.text}")
        else:
            print("Simulation started. Waiting 5s for observations to generate...")
            time.sleep(5)

    stats = run_single_team(
        base_url, admin_key, "E2E-Test-Team", duration_s, verbose=verbose
    )
    print_team_report(stats)

    # Stop simulation
    requests.post(
        f"{base_url}/admin/simulation/stop",
        headers={"X-API-Key": admin_key},
    )
    print("\nSimulation stopped.")
    return stats


def run_load_test(base_url, admin_key, num_teams, duration_s):
    """Run concurrent load test with multiple teams."""
    print(f"\n{'='*60}")
    print(f"Find My Force - Load Test")
    print(f"Server: {base_url}")
    print(f"Teams: {num_teams}")
    print(f"Duration: {duration_s}s per team")
    print(f"{'='*60}")

    # Check server health
    try:
        resp = requests.get(f"{base_url}/health", timeout=5)
        health = resp.json()
        print(f"Server status: {health.get('simulation_state', '?')}")
    except Exception as e:
        print(f"ERROR: Cannot reach server at {base_url}: {e}")
        sys.exit(1)

    # Start simulation if not running
    if health.get("simulation_state") != "running":
        print("Starting simulation...")
        resp = requests.post(
            f"{base_url}/admin/simulation/start",
            headers={"X-API-Key": admin_key},
        )
        if resp.status_code == 200:
            print("Simulation started. Waiting 5s for observations...")
            time.sleep(5)
        else:
            print(f"WARNING: Could not start simulation: {resp.status_code}")

    # Run all teams concurrently
    team_names = [f"LoadTest-Team-{i+1:02d}" for i in range(num_teams)]
    all_stats = []

    print(f"\nLaunching {num_teams} concurrent teams...")
    start = time.time()

    with ThreadPoolExecutor(max_workers=num_teams) as executor:
        futures = {
            executor.submit(
                run_single_team,
                base_url,
                admin_key,
                name,
                duration_s,
                poll_interval_s=2.0,
                verbose=False,
            ): name
            for name in team_names
        }

        for future in as_completed(futures):
            name = futures[future]
            try:
                stats = future.result()
                all_stats.append(stats)
                print(f"  {name} finished: {stats.observations_received} obs, "
                      f"{stats.submissions_made} subs, "
                      f"score={stats.final_score.get('total_score', 0):.1f}")
            except Exception as e:
                print(f"  {name} FAILED: {e}")

    elapsed = time.time() - start
    print(f"\nAll teams completed in {elapsed:.1f}s")

    # Aggregate statistics
    print(f"\n{'='*60}")
    print("AGGREGATE STATISTICS")
    print(f"{'='*60}")

    total_obs = sum(s.observations_received for s in all_stats)
    total_subs = sum(s.submissions_made for s in all_stats)
    total_accepted = sum(s.submissions_accepted for s in all_stats)
    total_errors = sum(len(s.errors) for s in all_stats)

    print(f"Total observations received: {total_obs}")
    print(f"Total submissions: {total_subs} (accepted={total_accepted})")
    print(f"Total errors: {total_errors}")

    all_poll_lats = [l for s in all_stats for l in s.poll_latencies_ms]
    all_sub_lats = [l for s in all_stats for l in s.submit_latencies_ms]

    if all_poll_lats:
        sorted_poll = sorted(all_poll_lats)
        print(f"Poll latency: median={statistics.median(all_poll_lats):.0f}ms, "
              f"p95={sorted_poll[int(len(sorted_poll)*0.95)]:.0f}ms, "
              f"p99={sorted_poll[int(len(sorted_poll)*0.99)]:.0f}ms, "
              f"max={max(all_poll_lats):.0f}ms")

    if all_sub_lats:
        sorted_sub = sorted(all_sub_lats)
        print(f"Submit latency: median={statistics.median(all_sub_lats):.0f}ms, "
              f"p95={sorted_sub[int(len(sorted_sub)*0.95)]:.0f}ms, "
              f"p99={sorted_sub[int(len(sorted_sub)*0.99)]:.0f}ms, "
              f"max={max(all_sub_lats):.0f}ms")

    scores = [s.final_score.get("total_score", 0) for s in all_stats if s.final_score]
    if scores:
        print(f"Scores: min={min(scores):.1f}, max={max(scores):.1f}, "
              f"mean={statistics.mean(scores):.1f}, "
              f"median={statistics.median(scores):.1f}")

    if total_errors > 0:
        print(f"\nError breakdown:")
        for s in all_stats:
            if s.errors:
                print(f"  {s.team_name}: {len(s.errors)} errors")
                for err in s.errors[:3]:
                    print(f"    - {err}")

    # Feasibility assessment
    print(f"\n{'='*60}")
    print("FEASIBILITY ASSESSMENT")
    print(f"{'='*60}")

    if total_obs == 0:
        print("WARNING: No observations received! Is the simulation running?")
    elif total_subs == 0:
        print("WARNING: No submissions made!")
    else:
        acceptance_rate = total_accepted / total_subs * 100 if total_subs > 0 else 0
        obs_per_team = total_obs / num_teams if num_teams > 0 else 0
        print(f"Observation rate: ~{obs_per_team / duration_s:.1f} obs/sec per team")
        print(f"Submission acceptance rate: {acceptance_rate:.0f}%")
        print(f"Error rate: {total_errors / max(total_subs + len(all_poll_lats), 1) * 100:.1f}%")

        if acceptance_rate > 90:
            print("PASS: Submission pipeline is working well")
        else:
            print("WARNING: High rejection rate - check for duplicate submissions or timing issues")

        if all_poll_lats and statistics.median(all_poll_lats) < 500:
            print("PASS: Poll latency is acceptable (<500ms median)")
        elif all_poll_lats:
            print(f"WARNING: Poll latency is high ({statistics.median(all_poll_lats):.0f}ms median)")

        if total_errors < total_subs * 0.05:
            print("PASS: Error rate is low (<5%)")
        else:
            print("WARNING: Error rate is high - investigate errors above")

        avg_score = statistics.mean(scores) if scores else 0
        if avg_score > 0:
            print(f"PASS: Naive classifier achieves non-zero scores (avg={avg_score:.1f})")
            print("  This confirms the challenge is feasible for participants with proper ML models")
        else:
            print("WARNING: All scores are zero - check scoring engine")

    # Stop simulation
    requests.post(
        f"{base_url}/admin/simulation/stop",
        headers={"X-API-Key": admin_key},
    )
    print("\nSimulation stopped.")

    # Cleanup: delete test teams
    print("Cleaning up test teams...")
    for s in all_stats:
        if s.team_id:
            requests.delete(
                f"{base_url}/admin/teams/{s.team_id}",
                headers={"X-API-Key": admin_key},
            )
    print("Done.")

    return all_stats


def main():
    parser = argparse.ArgumentParser(description="Find My Force E2E & Load Test")
    parser.add_argument("--url", default="http://localhost:8000", help="Server URL")
    parser.add_argument("--admin-key", required=True, help="Admin API key")
    parser.add_argument("--load-test", action="store_true", help="Run concurrent load test")
    parser.add_argument("--teams", type=int, default=11, help="Number of teams for load test")
    parser.add_argument("--duration", type=int, default=30, help="Test duration in seconds")
    args = parser.parse_args()

    if args.load_test:
        run_load_test(args.url, args.admin_key, args.teams, args.duration)
    else:
        run_e2e(args.url, args.admin_key, args.duration)


if __name__ == "__main__":
    main()
