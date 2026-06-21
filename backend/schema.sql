-- Run this script in your Supabase SQL Editor

-- 1. Create farms table
CREATE TABLE farms (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    lat FLOAT,
    lon FLOAT,
    polygon JSONB,
    area_ha FLOAT,
    field_area_ha FLOAT,
    address TEXT,
    soil_texture TEXT,
    ksat FLOAT,
    depth_to_water FLOAT,
    annual_rainfall FLOAT,
    aquifer_transmissivity FLOAT,
    aquifer_storativity FLOAT,
    twi FLOAT,
    well_diameter FLOAT,
    well_depth FLOAT,
    static_water_level FLOAT,
    current_water_level FLOAT,
    sediment_depth FLOAT,
    dead_storage FLOAT,
    well_age_days INTEGER,
    pump_power_hp FLOAT,
    pump_flow_lpm FLOAT,
    sustainability_score FLOAT,
    sufficiency_status TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT timezone('utc'::text, now()) NOT NULL
);

-- 2. Create users table
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL, -- Storing plain passwords or hashes
    role TEXT NOT NULL DEFAULT 'user',
    name TEXT,
    mobile TEXT,
    farm_id TEXT REFERENCES farms(id),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT timezone('utc'::text, now()) NOT NULL
);

-- 3. Create active_crops table
CREATE TABLE active_crops (
    id SERIAL PRIMARY KEY,
    farm_id TEXT REFERENCES farms(id) ON DELETE CASCADE,
    crop_type TEXT NOT NULL,
    planting_date DATE,
    harvest_date DATE,
    crop_area_ha FLOAT,
    stage TEXT,
    water_status TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT timezone('utc'::text, now()) NOT NULL
);

-- 4. Create sensors table
CREATE TABLE sensors (
    id TEXT PRIMARY KEY,
    farm_id TEXT REFERENCES farms(id) ON DELETE CASCADE,
    type TEXT NOT NULL,
    status TEXT DEFAULT 'online',
    value FLOAT,
    unit TEXT,
    battery INTEGER,
    last_updated TIMESTAMP WITH TIME ZONE DEFAULT timezone('utc'::text, now()) NOT NULL
);

-- 5. Create alerts table
CREATE TABLE alerts (
    id TEXT PRIMARY KEY,
    farm_id TEXT REFERENCES farms(id) ON DELETE CASCADE,
    type TEXT NOT NULL,
    message TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT timezone('utc'::text, now()) NOT NULL
);

-- 6. Insert initial mock data (from store.py)
INSERT INTO farms (id, name, lat, lon, area_ha, field_area_ha) VALUES
('farm-001', 'Farmer 1s Farm', 11.15, 78.95, 25.4, 2.0),
('farm-002', 'Farmer 2s Farm', 11.20, 79.00, 15.0, 1.5),
('farm-003', 'Farmer 3s Farm', 11.10, 78.90, 20.0, 3.0);

INSERT INTO users (username, password_hash, role, name, farm_id) VALUES
('admin@123', 'admin123', 'admin', 'Super Admin', NULL),
('farmer1', 'user123', 'user', 'Farmer One', 'farm-001'),
('farmer2', 'user123', 'user', 'Farmer Two', 'farm-002'),
('farmer3', 'user123', 'user', 'Farmer Three', 'farm-003');

INSERT INTO active_crops (farm_id, crop_type, crop_area_ha, stage, water_status) VALUES
('farm-001', 'Rice', 2.0, 'Vegetative', 'watered'),
('farm-001', 'Wheat', 1.0, 'Sowing', 'pending'),
('farm-001', 'Maize', 1.0, 'Germination', 'dry');

INSERT INTO sensors (id, farm_id, type, status, value, unit, battery) VALUES
('s001', 'farm-001', 'Water Level', 'online', 6.8, 'm', 82),
('s002', 'farm-001', 'Rain Gauge', 'online', 0.0, 'mm', 91),
('s003', 'farm-001', 'Temperature', 'online', 32.4, '°C', 67),
('s004', 'farm-001', 'Humidity', 'online', 68.2, '%', 75),
('s005', 'farm-001', 'Turbidity', 'warning', 42.1, 'NTU', 34);

INSERT INTO alerts (id, farm_id, type, message) VALUES
('a001', 'farm-001', 'warning', 'Water level below 50% capacity'),
('a002', 'farm-001', 'info', 'Satellite overpass completed — NDVI updated'),
('a003', 'farm-001', 'critical', 'Sensor s005 battery critical (34%)');
