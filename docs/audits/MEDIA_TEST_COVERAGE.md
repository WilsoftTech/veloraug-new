# Media test coverage

Brief Phase 11: where each required scenario is tested. All tests are in `services/api/tests/`. They use temporary folders, an in-memory stand-in for R2, and a local test Postgres, never production media or records.

Dated 30 November 2026. **Result:** 1,045 passed and 6 skipped on Windows (4 min 38 s). The 6 skips need Linux; the four media files that hold them were run again on Linux in Docker, 84 passed with none skipped. Ruff passes.

Three scenarios had no test of their own, and now do in `test_media_scenarios.py`: 1, 7 and 17.

| # | Scenario | Tests |
| --- | --- | --- |
| 1 | Successful upload and publication | `test_media_scenarios`: `test_an_upload_goes_from_its_key_to_ready_and_leaves_nothing_behind` (**new**: key → hooks → file → worker → R2 → ready → nothing left locally) |
| 2 | Successful verified cleanup | `test_media_publisher`: `test_publishing_uploads_everything_in_order_and_marks_it_ready` (local files go only after verification); `test_media_cleanup`: `test_the_dry_run_lists_exactly_what_apply_then_does` |
| 3 | Remote upload failure | `test_media_publisher`: `test_failures_wait_longer_each_time_then_give_up`, `test_a_failed_upload_stops_the_rest_and_sends_no_playlist` |
| 4 | Partial HLS publication | `test_media_publisher`: `test_a_failed_upload_stops_the_rest_and_sends_no_playlist`; `test_media_integrity`: `test_unfinished_playlists_are_refused_before_anything_is_sent`, `test_objects_left_by_an_earlier_attempt_are_counted_not_failed` |
| 5 | Missing HLS segments | `test_media_integrity`: `test_broken_converted_files_are_never_published`, `test_a_missing_or_short_object_is_caught`; `test_media_reconcile`: `test_a_missing_or_empty_chunk_breaks_the_film` |
| 6 | Remote integrity mismatch | `test_media_integrity`: `test_a_same_size_corrupt_copy_is_caught_by_its_md5`, `test_an_object_sent_in_parts_is_read_back_not_trusted_by_etag`, `test_a_corrupt_upload_keeps_the_original_publishing_with_its_files` |
| 7 | Database commit failure | `test_media_scenarios`: `test_a_commit_that_fails_leaves_the_film_publishing_with_its_files` (**new**: the final transaction rolls back whole; files stay; the next try finishes) |
| 8 | Cleanup interrupted midway | `test_media_cleanup`: `test_a_cleanup_that_crashes_midway_is_finished_by_the_next_run`, `test_a_run_that_died_leaves_its_pending_actions_marked_interrupted` |
| 9 | Duplicate cleanup requests | `test_media_cleanup`: `test_two_cleanups_never_run_at_once`; `test_admin_media`: `test_cleanup_requests_take_only_eligible_categories_one_at_a_time` |
| 10 | Active media protected from deletion | `test_media_cleanup`: `test_an_original_claimed_after_planning_is_left_alone`, `test_uploads_that_may_still_resume_are_never_ended` |
| 11 | Insufficient disk space | `test_media_lifecycle`: `test_running_out_of_disk_defers_without_counting_or_deleting`, `test_nothing_is_claimed_without_room_and_smaller_films_go_first`; `test_media_admission`: `test_levels_follow_projected_use` |
| 12 | Output size exceeded | `test_media_lifecycle`: `test_a_real_output_limit_still_fails_and_keeps_the_source`, `test_running_out_of_disk_is_not_called_an_output_limit` |
| 13 | Concurrent upload reservation race | `test_media_admission`: `test_simultaneous_uploads_never_overcommit_the_disk` |
| 14 | Expired upload session | `test_media_cleanup`: `test_an_expired_upload_is_marked_removed_before_its_files_go` |
| 15 | Active resumable upload protection | `test_media_cleanup`: `test_uploads_that_may_still_resume_are_never_ended`; `test_media_admission`: `test_the_worker_counts_what_uploads_still_owe_and_drops_stale_ones` |
| 16 | Worker termination during conversion | `test_media_worker`: `test_interrupted_work_is_put_back`; `test_media_lifecycle`: `test_a_live_lease_is_never_taken_or_recovered`. Stopped by a deploy (#44): `test_media_shutdown`: `test_a_conversion_cut_off_by_a_stop_is_handed_back_uncounted`, `test_a_converter_stopped_by_the_same_deploy_is_not_the_films_fault`, `test_a_stop_ends_ffmpeg_and_is_raised` |
| 17 | Worker termination during publication | `test_media_scenarios`: `test_a_publish_cut_off_by_a_dead_worker_is_finished_by_another` (**new**: another worker waits out the lease, replaces a half-sent chunk and finishes); `test_media_lifecycle`: `test_two_workers_never_publish_the_same_original`. Stopped by a deploy (#44): `test_media_shutdown`: `test_a_publish_cut_off_by_a_stop_is_handed_back_with_its_files` |
| 18 | Worker termination during cleanup | `test_media_cleanup`: `test_a_cleanup_that_crashes_midway_is_finished_by_the_next_run`; `test_media_publisher`: `test_a_file_that_cant_be_deleted_keeps_its_original_removing` |
| 19 | Converter restart | `test_media_lifecycle`: `test_a_converter_that_is_away_never_refuses_or_deletes_the_upload`, `test_an_unreachable_converter_is_unavailable_not_a_bad_file` |
| 20 | Remote storage outage | `test_media_publisher`: `test_failures_wait_longer_each_time_then_give_up`; `test_media_reconcile`: `test_an_unreadable_playlist_is_a_finding_not_a_crash` |
| 21 | Missing dedicated media mount | `test_media_lifecycle`: `test_a_missing_media_volume_stops_everything_and_fails_nothing`; `test_media_admission`: `test_no_snapshot_is_written_while_the_volume_is_missing` |
| 22 | Unexpected filesystem identity | `test_media_lifecycle`: `test_the_volume_guard_fails_closed` (wrong volume marker), `test_settings_build_the_policy_and_reject_a_marker_path` |
| 23 | Path traversal attempt | `test_media_cleanup`: `test_unsafe_paths_are_never_touched`; `test_media_hooks`: `test_filenames_are_tidied`; `test_media_publisher`: `test_r2_deletes_only_inside_one_originals_folder` (**new**) |
| 24 | Symlink deletion attempt | `test_media_lifecycle`: `test_remove_tree_never_follows_a_symbolic_link`; `test_media_cleanup`: `test_a_symbolic_link_is_unsafe`; `test_media_integrity`: `test_a_symbolic_link_in_the_output_is_never_uploaded`. Linux only |
| 25 | Unauthorized administrative action | `test_admin_media`: `test_nobody_but_an_admin_sees_or_does_anything`, `test_the_database_functions_refuse_a_non_admin_too` |
| 26 | Retry limit enforcement | `test_media_worker`: `test_conversion_is_tried_three_times_then_fails_with_a_reason`; `test_media_publisher`: `test_failures_wait_longer_each_time_then_give_up` |
| 27 | Permanent conversion failure | `test_media_worker`: `test_a_refused_file_is_explained_and_deleted`, `test_a_file_ffprobe_cant_read_is_refused` |
| 28 | Stale job recovery | `test_media_lifecycle`: `test_a_live_lease_is_never_taken_or_recovered`; `test_media_worker`: `test_interrupted_work_is_put_back` |
| 29 | Existing movie playback | `test_playback`: `test_a_ready_published_movie_is_granted`, `test_a_movie_with_nothing_ready_is_409` |
| 30 | Existing series playback | `test_viewer`: `test_an_episode_is_granted_by_its_item`, `test_unapproved_episodes_drafts_and_strangers_are_refused`; `test_downloads`: `test_an_episodes_file_names_its_season_and_episode` |
| 31 | Subscription and payment regression | `test_subscriptions.py`, `test_passes.py`, `test_pesapal.py`, `test_admin_payments.py`, `test_paid_runtime.py`: all pass in the full run |
| 32 | Backward compatibility with queued jobs | `test_media_lifecycle`: `test_an_existing_queued_original_from_before_0022_is_processed` |
| 33 | Storage reconciliation after restart | `test_media_worker`: `test_a_complete_upload_whose_hook_was_missed_is_received`; `test_media_lifecycle`: `test_the_storage_report_classifies_every_entry_and_deletes_nothing`; `test_media_reconcile` (18 tests) |
| 34 | Cleanup dry-run accuracy | `test_media_cleanup`: `test_the_dry_run_lists_exactly_what_apply_then_does` |
| 35 | Production cleanup disabled by default | `test_media_cleanup`: `test_cleanup_is_off_and_does_nothing_by_itself_by_default`, `test_apply_refuses_while_cleanup_is_disabled` |

Container lockdown (Phase 10, S2) is checked by `test_media_containers.py`. Safer deploys (#44: hand-back on stop, draining, what `deploy.sh` asks) by `test_media_shutdown.py`.

## What these tests don't do

- **Kill real processes.** Termination is simulated here: an expired lease, an exception partway, or a half-sent object. Real containers are killed at each stage by the staging recovery tests (#45), on a local stand-in for production: [STAGING_RECOVERY_TESTS.md](../operations/STAGING_RECOVERY_TESTS.md). They found a bug these tests couldn't, since they import the worker normally rather than run it with `python -m`.
- **Talk to R2.** The in-memory bucket behaves like R2 for what the code uses. The real bucket is checked by `scripts/check_r2.py` (9/9 on `veloraug-dev`).
- **Play video.** Playback tests check grants and states. Players on web and Android were last checked by hand.
