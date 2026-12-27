-- Only for installations with a pairs table lacking device_id.
ALTER TABLE pairs ADD COLUMN device_id INT UNSIGNED NULL,
 ADD FOREIGN KEY (device_id) REFERENCES devices(id) ON DELETE CASCADE;
