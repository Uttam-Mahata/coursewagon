import { Component } from '@angular/core';
import { RouterModule } from '@angular/router';

import { UiIconComponent } from '../shared/ui-icon/ui-icon.component';
import { FontAwesomeModule } from '@fortawesome/angular-fontawesome';
import { 
  faFacebook, 
  faTwitter, 
  faLinkedin, 
  faInstagram 
} from '@fortawesome/free-brands-svg-icons';
import { NavigationService } from '../services/navigation.service';

@Component({
    selector: 'app-footer',
    templateUrl: './footer.component.html',
    styleUrl: './footer.component.css',
    standalone: true,
    imports: [RouterModule, FontAwesomeModule, UiIconComponent],
})
export class FooterComponent {
  // Brand icons
  faFacebook = faFacebook;
  faTwitter = faTwitter;
  faLinkedin = faLinkedin;
  faInstagram = faInstagram;
  
  constructor(private navigationService: NavigationService) {}
  
  // Method to scroll to top when footer links are clicked
  scrollToTop(): void {
    this.navigationService.scrollToTop();
  }
}
