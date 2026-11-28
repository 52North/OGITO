import { ProjectConfigurationCodec, CenterWGS84Codec, ExtentWGS84Codec } from './project-config';

/**
 * Helper to build a valid project configuration with sensible defaults,
 * so each test focuses on the aspect under test.
 */
function validProject(overrides: any = {}) {
  return {
    name: 'Test Project',
    qgisProjectFilename: 'test.qgs',
    minZoom: 10,
    maxZoom: 20,
    initZoom: 15,
    nameSessionGroup: 'Sketch Layers',
    hiddenLayers: ['sketch_polygons', 'sketch_points', 'sketch_linestrings'],
    backgroundLayers: [{ title: 'Topographic Map', format: 'image/jpeg' }],
    sketchLayerPolygons: 'sketch_polygons',
    sketchLayerLinestrings: 'sketch_linestrings',
    sketchLayerPoints: 'sketch_points',
    rateMeasureLayers: [],
    ...overrides
  };
}

describe('ProjectConfigurationCodec', () => {

  it('accepts a valid project with only centerWGS84', () => {
    const config = validProject({ centerWGS84: { lat: 51.935, lon: 7.6521 } });
    const result = ProjectConfigurationCodec.decode(config);
    expect(result._tag).toBe('Right');
  });

  it('accepts a valid project with only extentWGS84 (center optional)', () => {
    // README documents that either centerWGS84 OR extentWGS84 must be set.
    // The codec must not reject a project that only defines an extent.
    const config = validProject({
      extentWGS84: {
        minLat: 32.88, minLon: 7.1,
        maxLat: 84.73, maxLon: 40.18
      }
    });
    const result = ProjectConfigurationCodec.decode(config);
    expect(result._tag).toBe('Right');
  });

  it('accepts a valid project with neither center nor extent', () => {
    const config = validProject({});
    const result = ProjectConfigurationCodec.decode(config);
    expect(result._tag).toBe('Right');
  });

  it('remains strict about the centerWGS84 shape when present', () => {
    const result = CenterWGS84Codec.decode({ lat: 51.935 });
    expect(result._tag).toBe('Left');
  });

  it('remains strict about the extentWGS84 shape when present', () => {
    const result = ExtentWGS84Codec.decode({ minLat: 1, maxLat: 2 });
    expect(result._tag).toBe('Left');
  });

  it('accepts the optional labels override using the documented key', () => {
    const config = validProject({
      centerWGS84: { lat: 51.935, lon: 7.6521 },
      labels: { Rating: { rankingA: 'Ranking A' } }
    });
    const result = ProjectConfigurationCodec.decode(config);
    expect(result._tag).toBe('Right');
  });

  it('rejects an invalid project (name must be a string)', () => {
    const config = validProject({ name: 42 });
    const result = ProjectConfigurationCodec.decode(config);
    expect(result._tag).toBe('Left');
  });

  it('rejects a project with an unknown mandatory field type', () => {
    const config = validProject({ hiddenLayers: 'not-an-array' });
    const result = ProjectConfigurationCodec.decode(config);
    expect(result._tag).toBe('Left');
  });
});
