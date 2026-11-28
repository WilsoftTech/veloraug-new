SELECT SUM(_sample_interval * double1) AS response_bytes
FROM veloraug_media
WHERE timestamp >= NOW() - INTERVAL '5' MINUTE
  AND index1 = 'media.response_bytes'
