# Agnes AI video provider for NEXORA

## What this integration does
- Adds an opt-in server-side connector for `agnes-video-2.5-flash`.
- Creates asynchronous text-to-video jobs and polls them by `video_id`.
- Saves completed MP4 files into the NEXORA project and attaches them to the selected scene.
- Keeps the API key on the server; it is never returned to the browser or written into project metadata.
- Does not enable itself, silently fall back to another provider, or submit requests automatically.

## Important pricing boundary
Agnes' official model page currently describes the Flash model as **free for a limited time**, while also listing a standard price of **US$0.025/second**. This is not a permanent free guarantee and may be account/offer dependent. Confirm that the current Agnes account dashboard shows $0 before enabling the connector. If it does not show $0, leave the connector disabled. See https://agnes-ai.com/en/docs/agnes-video-25-flash.

## Server-only configuration
Set these values in the deployment's private environment/secrets panel. Never put the API key in the browser, source code, or a chat message.

- `AGNES_API_KEY`: API key created in the Agnes platform.
- `NEXORA_AGNES_VIDEO_ENABLED=true`: operator opt-in.
- `NEXORA_AGNES_VIDEO_ZERO_COST_ACK=true`: operator confirms that the current account price is $0.

Both flags default to false. Each generation request must also include `confirm_zero_cost: true`. The server cannot independently guarantee a provider's future pricing; these gates are deliberate protections, not a billing guarantee.

## API
- `GET /agnes/video/status`: reports configuration state without exposing secrets.
- `POST /projects/{project_id}/agnes/video`: submits a 4–12 second 720P text-to-video job. Requires Studio authentication and `confirm_zero_cost: true`.
- `GET /projects/{project_id}/agnes/video/{video_id}`: polls a job and saves the finished MP4 to the project when completed.

The Flash API uses `POST /v1/videos` and `GET /agnesapi?video_id=...&model_name=agnes-video-2.5-flash`. Output size is fixed at 720P. The integration accepts only the documented Agnes output host and validates MP4 bytes before storing.

## Limits
- One clip per request; 4–12 seconds; 720P.
- A full episode must be assembled from multiple clips and rendered locally by NEXORA. It is not a single long-generation request.
- Agnes promotional availability, quotas, regional access, and prices can change. This integration has not been live-tested without a valid account key.
