import * as t from 'io-ts';

export interface ProjectConfiguration{
  name: string,
  qgisProjectFilename: string, //qgs filename only
  thumbnail?: string,
  minZoom: number,
  maxZoom: number,
  initZoom: number,
  extentWGS84?: {
    minLat: number,
    minLon: number,
    maxLat: number,
    maxLon: number
  },
  centerWGS84?: {
    lat: number,
    lon: number,
  }
  nameSessionGroup: string,
  hiddenLayers : string[],
  backgroundLayers : BackgroundLayer[]
  defaultVisibleLayers?: string[]
  streetSearch?: {
    layerName : string,
    property: string
  };
  geocoder?: {
    baseUrl: string,
    autoComplete?: boolean,
    limit?: number 
  }
  sketchLayerPolygons: string,
  sketchLayerLinestrings: string,
  sketchLayerPoints: string
  rateMeasureLayers: string[]
  labels?: Object
  customSketchLayerDefinitionsFiles?: string[];
  customSketchLayerPoints?: string;
  ratingLayerLimits?: {
    layerName: string,
    min: number, max: number
  }[],
  defaultBackgroundLayer?: DefaultBackgroundLayerConfig[]
  requiredRole?: string[]
  kobotoolbox_layer?: KoboToolboxLayer[]
}


export interface BackgroundLayer{
  title: string,
  format: "image/jpeg" | "image/png"
}

export interface KoboToolboxLayer{
  name: string,
  group: string,
  asset: string,
  icon?: string,
  iconHeightPxl?: number,
  // enforced server-side only (QGIS Server plugin) - not read anywhere in
  // this app, kept here only for schema-validation consistency
  approvedSubmissionsOnly?: boolean,
  hiddenProperties?: string[]
}

export interface OsmBackgroundLayerConfig{
  type: "OSM",
  name: string,
  legendURL?: string
}

export interface WmsBackgroundLayerConfig{
  type: "WMS",
  name: string,
  baseURL: string,
  layers: string[],
  attribution?: string,
  params?: Record<string, string>,
  projection?: string,
  legendURL?: string
}

export type DefaultBackgroundLayerConfig = OsmBackgroundLayerConfig | WmsBackgroundLayerConfig;



//codecs based on the interfaces
//used for checking project configuration
// must be updated when ProjectConfiguration definition is updated!
export const ExtentWGS84Codec = t.type({
  minLat: t.number,
  minLon: t.number,
  maxLat: t.number,
  maxLon: t.number
});

export const CenterWGS84Codec = t.type({
  lat: t.number,
  lon: t.number
});

export const BackgroundLayerCodec = t.type({
  title: t.string,
  format: t.string
});

export const StreetSearchCodec = t.type({
  layerName: t.string,
  property: t.string
});

export const GeocoderCodec = t.type({
  baseUrl: t.string,
  autoComplete: t.union([t.boolean, t.undefined]),
  limit: t.union([t.number, t.undefined])
});

export const RatingLimitCodec = t.type({
  layerName: t.string,
  min: t.number,
  max: t.number
})

export const KoboToolboxLayerCodec = t.type({
  name: t.string,
  group: t.string,
  asset: t.string,
  icon: t.union([t.string, t.undefined]),
  iconHeightPxl: t.union([t.number, t.undefined]),
  approvedSubmissionsOnly: t.union([t.boolean, t.undefined]),
  hiddenProperties: t.union([t.array(t.string), t.undefined])
});

export const OsmBackgroundLayerConfigCodec = t.type({
  type: t.literal("OSM"),
  name: t.string,
  legendURL: t.union([t.string, t.undefined])
});

export const WmsBackgroundLayerConfigCodec = t.type({
  type: t.literal("WMS"),
  name: t.string,
  baseURL: t.string,
  layers: t.array(t.string),
  attribution: t.union([t.string, t.undefined]),
  params: t.union([t.record(t.string, t.string), t.undefined]),
  projection: t.union([t.string, t.undefined]),
  legendURL: t.union([t.string, t.undefined])
});

export const DefaultBackgroundLayerConfigCodec = t.union([
  OsmBackgroundLayerConfigCodec,
  WmsBackgroundLayerConfigCodec
]);

export const ProjectConfigurationCodec = t.type({
  name: t.string,
  qgisProjectFilename: t.string,
  thumbnail: t.union([t.string, t.undefined]),
  minZoom: t.number,
  maxZoom: t.number,
  initZoom: t.number,
  extentWGS84: t.union([ExtentWGS84Codec, t.undefined]),
  centerWGS84: t.union([CenterWGS84Codec, t.undefined]),
  nameSessionGroup: t.string,
  hiddenLayers : t.array(t.string),
  backgroundLayers : t.array(BackgroundLayerCodec),
  defaultVisibleLayers: t.union([t.array(t.string), t.undefined]),
  streetSearch: t.union([StreetSearchCodec, t.undefined]),
  geocoder: t.union([GeocoderCodec, t.undefined]),
  sketchLayerPolygons: t.string,
  sketchLayerLinestrings: t.string,
  sketchLayerPoints: t.string,
  rateMeasureLayers: t.union([t.array(t.string), t.undefined]),
  labels: t.union([t.UnknownRecord, t.undefined]),
  customSketchLayerDefinitionsFiles: t.union([t.array(t.string), t.undefined]),
  customSketchLayerPoints: t.union([t.string, t.undefined]),
  ratingLayerLimits: t.union([t.array(RatingLimitCodec), t.undefined]),
  defaultBackgroundLayer: t.union([t.array(DefaultBackgroundLayerConfigCodec), t.undefined]),
  requiredRole: t.union([t.array(t.string), t.undefined]),
  kobotoolbox_layer: t.union([t.array(KoboToolboxLayerCodec), t.undefined])
});

