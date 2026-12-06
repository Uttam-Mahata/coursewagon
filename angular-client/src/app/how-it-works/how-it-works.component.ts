import { Component, OnInit } from '@angular/core';
import { RouterLink } from '@angular/router';
import { UiIconComponent } from '../shared/ui-icon/ui-icon.component';

@Component({
  selector: 'app-how-it-works',
  templateUrl: './how-it-works.component.html',
  styleUrls: ['./how-it-works.component.css'],
  imports: [RouterLink, UiIconComponent]
})
export class HowItWorksComponent implements OnInit {

  constructor() { }

  ngOnInit(): void {
    // Scroll to top on component load
    window.scrollTo(0, 0);
  }

}
