import { HttpEventType } from '@angular/common/http';
import { HttpClientTestingModule, HttpTestingController } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { Subject } from 'rxjs';
import Feature from 'ol/Feature';

import { AppconfigService } from '../config/appconfig.service';
import { LabelLutService } from '../config/label-lut.service';
import { CustomDialogService } from '../custom-dialog.service';
import { EditLayer } from '../map/map.component';
import { EditReportingComponent } from './edit-reporting.component';

describe('EditReportingComponent', () => {
  let component: EditReportingComponent;
  let fixture: ComponentFixture<EditReportingComponent>;
  let httpMock: HttpTestingController;
  let dialogServiceMock: {
    editMeldingen$: Subject<any>;
    raiseCustomDialogClosed: jasmine.Spy;
  };

  const makeFeature = (category: string): Feature => {
    const feature = new Feature();
    feature.set('category', category);
    return feature;
  };

  const makeLayer = (): EditLayer => ({
    layerName: 'reporting',
    olLayer: {
      getSource: () => ({
        removeFeature: jasmine.createSpy('removeFeature')
      })
    }
  } as unknown as EditLayer);

  beforeEach(async () => {
    dialogServiceMock = {
      editMeldingen$: new Subject<any>(),
      raiseCustomDialogClosed: jasmine.createSpy('raiseCustomDialogClosed')
    };

    await TestBed.configureTestingModule({
      imports: [HttpClientTestingModule],
      declarations: [EditReportingComponent],
      providers: [
        { provide: CustomDialogService, useValue: dialogServiceMock },
        {
          provide: AppconfigService,
          useValue: {
            getAppConfig: () => ({
              imageUploadService: '/upload',
              imageUploadFolder: '/uploads/'
            })
          }
        },
        {
          provide: LabelLutService,
          useValue: {
            hasLabel: () => false,
            getLabelForPropertyName: (_layer: string, prop: string) => prop
          }
        }
      ]
    }).compileComponents();
  });

  beforeEach(() => {
    fixture = TestBed.createComponent(EditReportingComponent);
    component = fixture.componentInstance;
    httpMock = TestBed.inject(HttpTestingController);
    fixture.detectChanges();
  });

  afterEach(() => {
    httpMock.verify();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });

  it('should cancel the pending upload when the dialog is aborted', () => {
    const layer = makeLayer();
    component.startDialog({ feature: makeFeature('catA'), layer });
    component.onFileSelected({ target: { files: [new File(['a'], 'a.jpg', { type: 'image/jpeg' })] } });

    component.submitDialog();
    const req = httpMock.expectOne('/upload');
    expect(req.cancelled).toBeFalse();

    component.abbortDialog();

    expect(req.cancelled).toBeTrue();
    expect(component.isUploadPending()).toBeFalse();
    expect(component.getVisibility()).toBeFalse();
  });

  it('should ignore stale upload events after cancelling A and opening B', () => {
    const staleUpload$ = new Subject<any>();
    spyOn<any>(component, 'uploadImage').and.returnValue(staleUpload$.asObservable());
    const alertSpy = spyOn(window, 'alert');
    const emissions: any[] = [];
    component.formSubmitted.subscribe((event: any) => emissions.push(event));

    const layer = makeLayer();
    const featureB = makeFeature('catB');

    component.startDialog({ feature: makeFeature('catA'), layer });
    component.description = 'Observation A';
    component.onFileSelected({ target: { files: [new File(['a'], 'a.jpg', { type: 'image/jpeg' })] } });
    component.submitDialog();

    component.abbortDialog();
    expect(staleUpload$.observers.length).toBe(0);

    component.startDialog({ feature: featureB, layer });
    component.description = 'Observation B';
    component.onFileSelected({ target: { files: [new File(['b'], 'b.jpg', { type: 'image/jpeg' })] } });

    staleUpload$.next({ type: HttpEventType.UploadProgress, loaded: 50, total: 100 });
    staleUpload$.next({ type: HttpEventType.Response, body: { filename: 'old-A.jpg' } });
    staleUpload$.error({ error: { error: 'late failure' } });
    staleUpload$.complete();

    expect(emissions.length).toBe(0);
    expect(component.getVisibility()).toBeTrue();
    expect(component.getUploadProgress()).toBe(0);
    expect(component.isUploadPending()).toBeFalse();
    expect(alertSpy).not.toHaveBeenCalled();
  });

  it('should still submit observation B normally with B photo', () => {
    const emissions: any[] = [];
    component.formSubmitted.subscribe((event: any) => emissions.push(event));

    const layer = makeLayer();
    const featureB = makeFeature('catB');

    component.startDialog({ feature: featureB, layer });
    component.description = 'Observation B';
    component.onFileSelected({ target: { files: [new File(['b'], 'b.jpg', { type: 'image/jpeg' })] } });
    component.submitDialog();

    const req = httpMock.expectOne('/upload');
    req.flush({ filename: 'new-B.jpg' });

    expect(emissions.length).toBe(1);
    expect(emissions[0].feature).toBe(featureB);
    expect(emissions[0].payload.text).toBe('Observation B');
    expect(emissions[0].payload.img).toBe('/uploads/new-B.jpg');
    expect(component.getVisibility()).toBeFalse();
  });

  it('should cancel a pending upload on destroy', () => {
    const layer = makeLayer();
    component.startDialog({ feature: makeFeature('catA'), layer });
    component.onFileSelected({ target: { files: [new File(['a'], 'a.jpg', { type: 'image/jpeg' })] } });

    component.submitDialog();
    const req = httpMock.expectOne('/upload');
    fixture.destroy();

    expect(req.cancelled).toBeTrue();
  });
});
