import { Component } from '@angular/core';
import { RouterModule } from '@angular/router';
import { UiIconComponent } from '../shared/ui-icon/ui-icon.component';
import { NavigationService } from '../services/navigation.service';

@Component({
    selector: 'app-home',
    templateUrl: './home.component.html',
    styleUrl: './home.component.css',
    standalone: true,
    imports: [RouterModule, UiIconComponent]
})
export class HomeComponent {
  constructor(private navigationService: NavigationService) {}

  scrollToTop(): void {
    this.navigationService.scrollToTop();
  }
}
