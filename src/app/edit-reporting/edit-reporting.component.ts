import { map, catchError } from "rxjs/operators";
import { AppConstants } from '../app-constants';
import  VectorLayer  from 'ol/layer/Vector';
import Feature  from 'ol/Feature';
import { Observable, Subscription } from 'rxjs';
import { CustomDialogService, EditedFeature } from '../custom-dialog.service';
import { Component, EventEmitter, OnDestroy, OnInit, Output } from '@angular/core';
import { HttpClient, HttpEvent, HttpEventType } from '@angular/common/http';
import { AppconfigService } from "../config/appconfig.service";
import { LabelLutService } from "../config/label-lut.service";
import VectorSource from "ol/source/Vector";
import { EditLayer } from "../map/map.component";

@Component({
  selector: 'app-edit-reporting',
  templateUrl: './edit-reporting.component.html',
  styleUrls: ['./edit-reporting.component.scss']
})
export class EditReportingComponent implements OnInit, OnDestroy {

  @Output() formSubmitted = new EventEmitter<any>();

  private subToInitDialog : Subscription;
  private uploadSub: Subscription = null;
  private activeDialogId = 0;
  private isVisible: boolean = false;
  private feature : Feature;
  private layer: EditLayer;
  //form values
  public priorities = ["none", "low", "medium", "high"]
  private nonePriority = this.priorities[0];
  public description: string;
  public date: string = new Date().toISOString().slice(0, 10);
  public imageDescription: string;
  public address: string;
  public isGoodExample: string = "true";
  public priority: string = this.nonePriority;
  private categoryAttr = "category";
  public imageFile: File = null;
  private serverImageFileName: string;
  private uploadPending = false;
  private uploadProgress = 0;

  constructor(private customDialogInitializer: CustomDialogService, private http: HttpClient, private config: AppconfigService, private labelLUT: LabelLutService) {

    this.subToInitDialog = this.customDialogInitializer.editMeldingen$.subscribe(
      (data) => {
        console.log("received edit meldingen event")
        this.startDialog(data);
      },
      (error) => {console.log('Error in subscription to customDialogService.editMeldingen$'); }
    );
   }

  ngOnInit(): void {
  }

  ngOnDestroy(): void {
    this.activeDialogId++;
    this.cancelActiveUpload();
  }


  public getVisibility() : boolean {
    return this.isVisible;
  }

  public isUploadPending() : boolean {
    return this.uploadPending;
  }

  public getUploadProgress() : Number {
    return this.uploadProgress;
  }

  public startDialog(newFeature: EditedFeature): void{
    this.activeDialogId++;
    this.cancelActiveUpload();
    this.feature = newFeature.feature;
    this.layer = newFeature.layer;
    this.isVisible = true;

    this.date = new Date().toISOString().slice(0, 10); //today
  }

  public abbortDialog(){
    if(this.feature && this.layer){
      try{
      this.layer.olLayer.getSource().removeFeature(this.feature); //clean feature if dialog is abborted
      }catch(err){
        console.error("error while removing edit feautre" , err);
      }
    }


    this.customDialogInitializer.raiseCustomDialogClosed(this.layer.layerName, true);
    this.resetValues()
  }

  public submitDialog(){
    if (this.uploadPending) {
      return;
    }

    if(this.imageFile){ //upload image before submit
      const dialogId = this.activeDialogId;
      const uploadingFileName = this.imageFile.name;
      console.log("start upload of file " + uploadingFileName)
      this.uploadPending = true;
      this.uploadProgress = 0;
      const sub = this.uploadImage(this.imageFile, this.config.getAppConfig().imageUploadService).subscribe(
        resp => {
          if (dialogId !== this.activeDialogId) {
            return;
          }
          if (resp.type === HttpEventType.Response) { //complete
              console.log("successfully uploaded image " + uploadingFileName);
              this.serverImageFileName = this.config.getAppConfig().imageUploadFolder + resp.body["filename"];

              this.publishData()
          }
          if (resp.type === HttpEventType.UploadProgress) { //progress update
              const percentDone = Math.round(100 * resp.loaded / resp.total);
              console.log('upload progress ' + percentDone + '%');
              this.uploadProgress = percentDone;
          }
        },
        err => {
          if (dialogId !== this.activeDialogId) {
            return;
          }
          console.log("Error while uploading file  " + uploadingFileName);
          console.error(err);
          alert("Could not upload image to the server. \n " + err["error"]["error"])
        }
      );
      sub.add(() => {
        if (this.uploadSub === sub) {
          this.uploadSub = null;
        }
        if (dialogId !== this.activeDialogId) {
          return;
        }
        this.uploadPending = false;
        this.uploadProgress = 0;
      });
      if (!sub.closed && dialogId === this.activeDialogId) {
        this.uploadSub = sub;
      } else if (!sub.closed) {
        sub.unsubscribe();
      }
    }else{
      this.publishData()
    }
  }

  private publishData(resetForm : boolean = true){
    var goodExampleBool = JSON.parse(this.isGoodExample.trim()) //convert to bool
    var payload = {
      text: (this.description) ? this.description.trim() : "", //attributes must match database table columns
      date: new Date(this.date),
      helpfulness: goodExampleBool,
      priority: (goodExampleBool) ? this.nonePriority : this.priority,
      img: this.serverImageFileName,
      alt_img: (this.imageFile) ? this.imageDescription : null,
      address: (this.imageFile) ? this.address : null,
      category: this.feature.getProperties()[this.categoryAttr]
    }

    console.log("submit reporting: ");
    console.log(payload)
    this.formSubmitted.emit({payload: payload, feature: this.feature, layerName: this.layer.layerName});

    if(resetForm){
      this.customDialogInitializer.raiseCustomDialogClosed(this.layer.layerName, false);
      this.resetValues()
    }
  }

  public isButtonDisabled(){
    var invalidDescrpiton = !this.description || this.description.trim().length === 0;
    var invalidImageDescription = (this.imageFile && (!this.imageDescription ||this.imageDescription.trim().length === 0))

    //return (invalidDescrpiton ||invalidImageDescription || this.uploadPending)
    return this.uploadPending; //no mandatory fields only disable button during image upload
  }

  public onFileSelected(event){
    const selectedFile : File = event.target.files[0];

    if (selectedFile) {
      this.imageFile = selectedFile;
      console.log(this.imageFile.name)
    }else{
      this.imageFile = null;
    }
  }

  getLabel(propertyName: string, defaultLabel: string){
    if(this.labelLUT.hasLabel(this.layer.layerName, propertyName)){
      return this.labelLUT.getLabelForPropertyName(this.layer.layerName, propertyName);
    }else{
      return defaultLabel
    }
  }

  private cancelActiveUpload(): void {
    if (this.uploadSub) {
      const sub = this.uploadSub;
      this.uploadSub = null;
      sub.unsubscribe();
    }
  }

  private resetValues(){
    this.activeDialogId++;
    this.cancelActiveUpload();
    this.isVisible = false;
    this.feature = null;
    this.layer = null;

    this.description = null;
    this.priority = this.nonePriority;
    this.isGoodExample = "true";
    this.imageDescription = null;
    this.imageFile = null;
    this.address = null;
    this.serverImageFileName = null;
    this.uploadPending = false;
    this.uploadProgress = 0;
  }

  private uploadImage(file: File, destPath: string) : Observable<any>{
    const formData = new FormData();
    formData.append("image", file, file.name);
    //post image to backend server
    return this.http
    .post(destPath , formData ,  {reportProgress: true, observe: 'events'});

  }
}
