import { GeocoderComponent } from './geocoder.component';
import { Subject, of } from 'rxjs';

describe('Geocoder project switch', () => {

  it('should fetch new results when switching projects', () => {

    const project$ = new Subject<any>();
    const visibility$ = new Subject<any>();

    const openLayersService = {
      qgsProjectUrl$: project$,
      showGeocodingComponent$: visibility$
    };

    const http = {
      get: jasmine.createSpy('get').and.callFake(
        (url: string) => of({
          results: [{
            label: url.includes('munster')
              ? 'Central Station, Munster'
              : 'Central Station, Berlin',
            latitude: 52,
            longitude: 10
          }]
        })
      )
    };

    const component = new GeocoderComponent(
      openLayersService as any,
      http as any,
      {} as any,
      { detectChanges: () => {} } as any
    );

    component.geocoderSelect = {
      open: () => {},
      close: () => {}
    } as any;

    component.ngOnInit();

    // First project
    project$.next({
      geocoder: {
        baseUrl: 'http://localhost:8080/munster',
        autoComplete: false
      }
    });

    component.userInput = 'Central Station';
    component.executeGeocodingRequest();

    expect(http.get).toHaveBeenCalledTimes(1);

    expect(component.currentResults[0].label)
      .toBe('Central Station, Munster');

    // Switch to Berlin
    project$.next({
      geocoder: {
        baseUrl: 'http://localhost:8080/berlin',
        autoComplete: false
      }
    });

    // Search using the same text
    component.userInput = 'Central Station';
    component.executeGeocodingRequest();

    expect(http.get).toHaveBeenCalledTimes(2);

    expect(component.currentResults[0].label)
      .toBe('Central Station, Berlin');

    component.ngOnDestroy();
  });

});