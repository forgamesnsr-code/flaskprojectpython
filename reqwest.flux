from(bucket: "mydb")
  |> range(start: 2025-11-11T01:31:00.000Z, stop: 2025-11-11T01:40:30.000Z)
  |> filter(fn: (r) => r["_measurement"] == "sensor_data_id10_shift5_new" or r["_measurement"] == "sensors_data_id10")
  |> yield(name: "mean")